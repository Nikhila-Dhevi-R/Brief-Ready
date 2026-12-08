from app.schemas.requirements import RequirementRecord
from app.services.prompt_generator import PromptGenerator
from fastapi.testclient import TestClient
from app.main import create_app
from app.routes.auth import current_user
from app.routes.brief import get_prompt_generator


class FakeGemini:
    def __init__(self):
        self.calls = []

    def generate_json(self, system_instruction, user_prompt, temperature=0.1):
        self.calls.append(user_prompt)
        if len(self.calls) == 1:
            return {'sections': [{'title': 'Scope & Pages', 'statements': ['Develop an event website.', 'Add online payments.']}, {'title': 'Budget', 'statements': ['To be confirmed']}]}
        return {'supported': [0]}


def test_prompt_uses_confirmed_context_and_drops_rejected_statements():
    client = FakeGemini()
    records = [
        RequirementRecord(id='1', requirement='Event website', category='Scope & Pages', status='Confirmed', source_type='original_request', source_quote='event website'),
        RequirementRecord(id='2', requirement='Secret budget', category='Budget', status='Missing', source_type='ai_suggestion'),
    ]
    result = PromptGenerator(client).generate(records)
    assert 'Develop an event website.' in result
    assert 'online payments' not in result
    assert 'To be confirmed' not in result
    assert 'Secret budget' not in client.calls[0]


def test_prompt_endpoint_requires_authentication_and_returns_generated_prompt():
    app = create_app()
    client = TestClient(app)
    assert client.post('/api/brief/prompt', json={'requirements': []}).status_code == 401
    app.dependency_overrides[current_user] = lambda: {'name': 'Test'}
    app.dependency_overrides[get_prompt_generator] = lambda: PromptGenerator(FakeGemini())
    response = client.post('/api/brief/prompt', json={'requirements': [{'id': '1', 'requirement': 'Event website', 'category': 'Scope & Pages', 'status': 'Confirmed', 'source_type': 'original_request', 'source_quote': 'event website'}]})
    assert response.status_code == 200
    assert response.json()['prompt'] == '## Scope & Pages\n\n- Develop an event website.'


def test_prompt_supports_paragraphs_and_reasonable_suggested_page_details():
    class DetailedGemini:
        def __init__(self):
            self.instructions = []

        def generate_json(self, system_instruction, user_prompt, temperature=0.1):
            self.instructions.append(system_instruction)
            if len(self.instructions) == 1:
                return {'sections': [{'title': 'Scope & Pages', 'statements': [{'type': 'paragraph', 'text': 'Develop an event website.'}, {'type': 'bullet', 'text': '**Home:** Introduce the business and highlight its services.'}]}]}
            return {'supported': [0, 1]}

    client = DetailedGemini()
    records = [RequirementRecord(id='1', requirement='Event website', category='Scope & Pages', status='Confirmed', source_type='original_request', source_quote='Build an event website with a Home page.')]
    result = PromptGenerator(client).generate(records)
    assert '## Scope & Pages\n\nDevelop an event website.\n\n- **Home:** Introduce the business' in result
    assert 'reasonable' in client.instructions[0].lower()


def test_contact_form_only_drops_extra_booking_form_even_if_reviewer_accepts_it():
    class LenientGemini:
        def __init__(self): self.calls = 0
        def generate_json(self, *args, **kwargs):
            self.calls += 1
            return {'sections': [{'title': 'Functional', 'statements': ['Include a contact form.', 'Add a booking form.']}]} if self.calls == 1 else {'supported': [0, 1]}
    records = [RequirementRecord(id='1', requirement='Contact form only', category='Functional', status='Confirmed', source_type='original_request', source_quote='Use a contact form only.')]
    result = PromptGenerator(LenientGemini()).generate(records)
    assert 'contact form' in result
    assert 'booking form' not in result


def test_retries_invalid_json_response_once():
    from app.services.gemini_client import GeminiResponseError
    class FlakyGemini:
        def __init__(self): self.calls = 0
        def generate_json(self, *args, **kwargs):
            self.calls += 1
            if self.calls == 1: raise GeminiResponseError('Malformed JSON')
            if self.calls == 2: return {'sections': [{'title': 'Scope', 'statements': ['Build a website.']}]}
            return {'supported': [0]}
    client = FlakyGemini()
    records = [RequirementRecord(id='1', requirement='Website', category='Scope', status='Confirmed', source_type='original_request', source_quote='Build a website.')]
    assert 'Build a website.' in PromptGenerator(client).generate(records)
    assert client.calls == 3
