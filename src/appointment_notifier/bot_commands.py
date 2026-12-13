import re


def normalize_command(token: str) -> str:
    command = token.split('@', 1)[0].lower()
    if command == '/adduser':
        return '/allow'
    return command


def split_user_identifier(value: str) -> tuple[str | None, str | None]:
    value = value.strip()
    if re.fullmatch(r'-?[0-9]+', value):
        num_value = int(value)
        if num_value == 0:
            raise ValueError('Usage: Non-zero integer or valid username')
        return (str(num_value), None)
    if value.startswith('@'):
        value = value[1:]
    if re.fullmatch(r'[A-Za-z0-9_]{1,32}', value):
        return (None, value.lower())
    raise ValueError('Usage: Valid username or non-zero integer')


def parse_allow_command(command: str) -> tuple[str | None, str | None, bool]:
    tokens = command.split()
    if len(tokens) not in (2, 3):
        raise ValueError('Usage: /allow <user> [owner]')
    normalized_command = normalize_command(tokens[0])
    if normalized_command != '/allow':
        raise ValueError('Usage: /allow <user> [owner]')
    chat_id, username = split_user_identifier(tokens[1])
    if len(tokens) == 3:
        if tokens[2].casefold() != 'owner':
            raise ValueError('Usage: /allow <user> [owner]')
        return (chat_id, username, True)
    return (chat_id, username, False)

USER_MANAGEMENT_HELP = (
    "\nUser management:\n"
    "/whoami - show your Telegram identifiers\n"
    "/users - list allowed users (owner only)\n"
    "/allow <chat_id|@username> [owner] - add a user (owner only)\n"
    "/adduser - alias for /allow (owner only)\n"
    "/revoke <chat_id|@username> - remove a non-owner (owner only)\n"
)


def access_denied_reply(command: str, identity: str | None, private: bool) -> str | None:
    if not private:
        return None
    if command == "/whoami":
        return identity
    return "You are not authorized to use this bot. Use /whoami and ask a bot owner to /allow your chat ID or @username."


def split_reply(text: str, limit: int = 4000) -> list[str]:
    """Preserve the reply while bounding each message in UTF-16 code units."""
    if type(limit) is not int or not 1 <= limit <= 4000:
        raise ValueError("limit must be an integer between 1 and 4000")
    chunks: list[str] = []
    start = units = 0
    for index, char in enumerate(text):
        width = 2 if ord(char) > 0xFFFF else 1
        if width > limit:
            raise ValueError("limit cannot fit a character")
        if units + width > limit:
            chunks.append(text[start:index])
            start, units = index, 0
        units += width
    if start < len(text):
        chunks.append(text[start:])
    return chunks
