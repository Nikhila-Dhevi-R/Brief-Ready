from app.schemas.requirements import RequirementRecord
from app.services.prompt_chat import PromptChatService
from fastapi.testclient import TestClient
from app.main import create_app
from app.routes.auth import current_user
from app.routes.clarifications import get_prompt_chat_service


class FakeGemini:
    def generate_json(self, system_instruction, user_prompt, temperature=0.1):
        return {'facts': [
            {'evidence': 'Use blue', 'category': 'Design & Branding', 'status': 'confirmed', 'target_id': 'color'},
            {'evidence': 'Add a payment gateway', 'category': 'Functional', 'status': 'confirmed', 'target_id': None},
        ], 'reply': 'Would you like a specific shade of blue?'}


def test_chat_uses_actual_user_text_and_asks_contextual_follow_up():
    records = [RequirementRecord(id='color', requirement='Brand colour', category='Design & Branding', status='Missing', source_type='ai_suggestion')]
    result = PromptChatService(FakeGemini()).respond('Build an event site', records, [], 'Use blue')
    assert result['requirements'][0].status.value == 'Confirmed'
    assert result['requirements'][0].user_answer == 'Use blue'
    assert len(result['requirements']) == 1  # fabricated payment detail is discarded
    assert 'blue' in result['reply']


def test_uncertain_message_is_not_promoted_to_confirmed():
    class MaybeGemini:
        def generate_json(self, *args, **kwargs):
            return {'facts': [{'evidence': 'Maybe use blue', 'category': 'Design', 'status': 'confirmed'}], 'reply': 'Is blue your final choice?'}
    result = PromptChatService(MaybeGemini()).respond('Build a site', [], [], 'Maybe use blue')
    assert result['requirements'][0].status.value == 'Unclear'


def test_uncertainty_cannot_be_removed_from_a_selected_quote():
    class PartialQuoteGemini:
        def generate_json(self, *args, **kwargs):
            return {'facts': [{'evidence': 'use blue', 'category': 'Design', 'status': 'confirmed'}], 'reply': 'Is blue final?'}
    result = PromptChatService(PartialQuoteGemini()).respond('Build a site', [], [], 'Maybe use blue')
    assert result['requirements'][0].status.value == 'Unclear'


def test_chat_endpoint_requires_auth_and_returns_updated_requirements():
    app = create_app()
    client = TestClient(app)
    payload = {'original_request': 'Build an event site', 'requirements': [{'id': 'color', 'requirement': 'Brand colour', 'category': 'Design & Branding', 'status': 'Missing', 'source_type': 'ai_suggestion'}], 'history': [], 'message': 'Use blue'}
    assert client.post('/api/clarifications/chat', json=payload).status_code == 401
    app.dependency_overrides[current_user] = lambda: {'name': 'Test'}
    app.dependency_overrides[get_prompt_chat_service] = lambda: PromptChatService(FakeGemini())
    result = client.post('/api/clarifications/chat', json=payload)
    assert result.status_code == 200
    assert result.json()['requirements'][0]['user_answer'] == 'Use blue'
    assert result.json()['completeness']['confirmed_count'] == 1
