"""Independent command-dispatch and permission regression matrix (no network)."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from appointment_notifier.bot_listener import TelegramBotCommandListener
from appointment_notifier.config import TelegramAlertSettings
from appointment_notifier.store import AlertStore


@pytest.fixture
def bot(tmp_path):
    store = AlertStore(tmp_path / 'commands.sqlite3')
    listener = TelegramBotCommandListener(TelegramAlertSettings(True, 'test-token', ('100', '200'), (), ('100',), ()), store)
    sent = []
    listener._api_json = lambda method, params: sent.append((method, params)) or {'ok': True, 'result': {'message_id': 1}}
    yield listener, sent
    store.close()


def update(text, actor=100, kind='private'):
    return {'message': {'chat': {'id': actor, 'type': kind}, 'from': {'id': actor}, 'text': text}}


@pytest.mark.parametrize('scope', ['combined', 'visa', 'talos'])
@pytest.mark.parametrize('command', ['/allow', '/adduser', '/ADDUSER@ExampleBot'])
def test_owner_user_add_aliases_through_real_dispatch(bot, scope, command):
    listener, sent = bot
    listener.scope = scope
    asyncio.run(listener._handle_update(update(command + ' @sample_friend')))
    assert sent[-1][1]['text'] == 'Allowed @sample_friend.'
    assert listener.store.bot_user_allowed(chat_id=None, username='sample_friend')


@pytest.mark.parametrize('command', ['/allow @', '/adduser', '/allow @@bad', '/allow @user admin', '/allow @user owner extra', '/revoke @'])
def test_bad_admin_input_replies_without_crashing_or_mutation(bot, command):
    listener, sent = bot
    before = listener.store.bot_user_count()
    asyncio.run(listener._handle_update(update(command)))
    assert 'Usage:' in sent[-1][1]['text']
    assert listener.store.bot_user_count() == before


@pytest.mark.parametrize('command', ['/allow @sample_friend', '/adduser @sample_friend', '/revoke 100', '/users'])
def test_non_owner_cannot_manage_users(bot, command):
    listener, sent = bot
    before = listener.store.bot_user_count()
    asyncio.run(listener._handle_update(update(command, actor=200)))
    assert 'Only bot owners' in sent[-1][1]['text']
    assert listener.store.bot_user_count() == before
    assert listener.store.bot_user_is_owner(chat_id='100', username=None)


@pytest.mark.parametrize('command', ['/whoami', '/help', '/start', '/allow @friend', '/adduser @friend', '/current', '/ask hello'])
def test_unauthorized_private_commands_are_not_silently_dropped(bot, command):
    listener, sent = bot
    before = listener.store.bot_user_count()
    asyncio.run(listener._handle_update(update(command, actor=300)))
    assert sent, command
    response = sent[-1][1]['text']
    assert '300' in response or 'not authorized' in response.lower() or '/whoami' in response
    assert listener.store.bot_user_count() == before
    assert not listener.store.bot_user_allowed(chat_id='300', username=None)


def test_unauthorized_group_messages_remain_ignored(bot):
    listener, sent = bot
    asyncio.run(listener._handle_update(update('/allow @friend', actor=-300, kind='group')))
    assert sent == []


@pytest.mark.parametrize("scope", ["visa", "talos", "combined"])
@pytest.mark.parametrize("command", ["/help", "/help visa", "/help talos", "/help invalid", "/start"])
@pytest.mark.parametrize("role", ["manager", "member", "unauthorized", "group"])
def test_help_only_shows_admin_commands_to_private_managers(bot, scope, command, role):
    listener, sent = bot
    listener.scope = scope
    actor = {"manager": 100, "member": 200, "unauthorized": 300, "group": -400}[role]
    if role == "group":
        listener.store.ensure_bot_user(chat_id=str(actor))
        message = update(command, actor=actor, kind="supergroup")
        message["message"]["from"]["id"] = 100
    else:
        message = update(command, actor=actor)
    asyncio.run(listener._handle_update(message))

    text = sent[-1][1]["text"]
    assert "/whoami" in text
    for admin_command in ("/users", "/allow", "/adduser", "/revoke"):
        assert (admin_command in text) == (role == "manager")


@pytest.mark.parametrize('command', [
    '/start', '/help', '/help visa', '/help talos', '/current', '/last', '/status', '/trend',
    '/forget', '/whoami', '/users', '/allow @sample_friend', '/revoke @missing_user',
    '/talos question', '/scout question', '/a2a', '/protocol', '/agentcard', '/tasks',
    '/task list', '/task get', '/task wait', '/task cancel', '/task invalid', '/rpc',
    '/rpc invalid-json', '/rpc {"jsonrpc":"2.0","id":1,"method":"GetExtendedAgentCard"}',
    '/startups', '/founders', '/sync', '/campaign focus', '/outreach focus', '/ask question',
])
@pytest.mark.parametrize('scope', ['visa', 'talos', 'combined'])
def test_all_supported_commands_reply_or_dispatch_without_live_services(bot, command, scope):
    listener, sent = bot
    listener.scope = scope
    async def stream(chat_id, question, domain, **kwargs):
        sent.append(('sendMessage', {'chat_id': chat_id, 'text': 'fixture queued ' + domain}))
    async def campaign(chat_id, focus):
        sent.append(('sendMessage', {'chat_id': chat_id, 'text': 'fixture campaign'}))
    listener._dispatch_a2a_streaming = stream
    listener._campaign_command = campaign
    asyncio.run(listener._handle_update(update(command)))
    assert sent, (scope, command)
    assert 'Unknown command' not in sent[-1][1]['text']


def test_argument_whitespace_and_bot_suffix_are_preserved(bot):
    listener, sent = bot
    listener._dispatch_a2a_streaming = AsyncMock()
    asyncio.run(listener._handle_update(update('/ASK@ExampleBot\nquestion with spaces')))
    assert listener._dispatch_a2a_streaming.call_args.args[1] == 'question with spaces'


def test_bad_command_does_not_block_following_poll_update(bot):
    listener, sent = bot
    updates = [{'update_id': 10, **update('/allow @')}, {'update_id': 11, **update('/whoami')}]
    def api(method, params):
        if method == 'getUpdates':
            return {'ok': True, 'result': updates}
        sent.append((method, params))
        return {'ok': True}
    listener._api_json = api
    asyncio.run(listener._poll_once())
    assert listener.store.get_state('telegram_bot_update_offset') == '12'
    assert any('Chat ID:' in params['text'] for _, params in sent)


def test_long_user_list_is_sent_in_bounded_chunks(bot):
    listener, sent = bot
    for i in range(150):
        listener.store.ensure_bot_user(username=f'sample_user_{i:04d}_long_identifier')
    asyncio.run(listener._handle_update(update('/users')))
    replies = [params['text'] for method, params in sent if method == 'sendMessage']
    assert len(replies) > 1
    assert all(len(text) <= 4000 for text in replies)
    assert 'sample_user_0149' in ''.join(replies)


@pytest.mark.parametrize("scope", ["combined", "visa", "talos"])
@pytest.mark.parametrize("topic", ["", "visa", "talos", "invalid"])
def test_help_selects_topic_or_scope(bot, scope, topic):
    listener, sent = bot
    listener.scope = scope
    command = "/HELP@ExampleBot"
    if topic:
        command += "\t" + topic.upper()
    asyncio.run(listener._handle_update(update(command)))

    assert len(sent) == 1
    method, params = sent[0]
    assert method == "sendMessage"
    reply = params["text"]
    expected = topic if topic in {"visa", "talos"} else scope
    assert ("/current - " in reply) == (expected in {"combined", "visa"})
    assert ("/talos <question>" in reply) == (expected in {"combined", "talos"})
    assert reply.startswith("Usage:") == (topic == "invalid")
    assert "/status - " in reply and "/forget - " in reply
    assert len(reply.encode("utf-16-le")) // 2 <= 4000


def test_only_configured_private_id_can_grant_access(bot):
    listener, sent = bot
    listener.store.ensure_bot_user(chat_id="200", username="former_owner", is_owner=True)
    listener.store.ensure_bot_user(chat_id="-400", is_owner=True)
    attempts = [
        update("/adduser @candidate", actor=200),
        update("/allow @candidate", actor=-400, kind="supergroup"),
        update("/adduser @candidate"),
        update("/allow @candidate owner"),
    ]
    attempts[2]["message"]["from"] = {"id": 200, "username": "former_owner"}
    for attempt in attempts:
        asyncio.run(listener._handle_update(attempt))
        assert not listener.store.bot_user_allowed(chat_id=None, username="candidate")
        assert "Only bot owners" in sent[-1][1]["text"] or "Usage:" in sent[-1][1]["text"]

    listener.owner_chat_ids.add("200")
    asyncio.run(listener._handle_update(update("/allow @candidate", actor=200)))
    assert sent[-1][1]["text"] == "Allowed @candidate."
    assert not listener.store.bot_user_is_owner(chat_id=None, username="candidate")
