import unittest
from appointment_notifier.bot_commands import (
    USER_MANAGEMENT_HELP, access_denied_reply, normalize_command,
    parse_allow_command, split_reply, split_user_identifier,
)

class Commands(unittest.TestCase):
    def test_alias_and_mentions(self):
        for token in ("/adduser", "/ADDUSER", "/adduser@ExampleBot"):
            self.assertEqual(normalize_command(token), "/allow")
        self.assertEqual(normalize_command("/task@ExampleBot"), "/task")
    def test_identifiers(self):
        self.assertEqual(split_user_identifier(" @Sample_User "), (None,"sample_user"))
        self.assertEqual(split_user_identifier("short"), (None,"short"))
        self.assertEqual(split_user_identifier("100"), ("100",None))
        self.assertEqual(split_user_identifier("-100200"), ("-100200",None))
    def test_invalid_identifiers(self):
        for value in ("", "@", "@@name", "--100", "0", "https://t.me/friend", "bad-name", "a b", "a"*33):
            with self.subTest(value=value),self.assertRaises(ValueError):
                split_user_identifier(value)
    def test_allow(self):
        self.assertEqual(parse_allow_command("/allow @Sample_User"),(None,"sample_user",False))
        self.assertEqual(parse_allow_command("/adduser@ExampleBot\t100\tOWNER"),("100",None,True))
    def test_bad_allow(self):
        for text in ("/allow", "/adduser @", "/allow @user admin", "/allow @user owner extra", "/help @user"):
            with self.subTest(text=text),self.assertRaises(ValueError):
                parse_allow_command(text)

class Replies(unittest.TestCase):
    def test_chunks(self):
        for text in ("x"*9001,"🚀"*3000,"a\nb\n"*2000):
            parts=split_reply(text)
            self.assertEqual("".join(parts),text)
            self.assertTrue(all(0<len(p.encode("utf-16-le"))//2<=4000 for p in parts))
        self.assertEqual(split_reply(""),[])
    def test_bad_limits(self):
        for limit in (0,True,4001):
            with self.assertRaises(ValueError):split_reply("a",limit)
    def test_access_feedback(self):
        self.assertIsNone(access_denied_reply("/allow",None,False))
        self.assertEqual(access_denied_reply("/whoami","Chat ID: 300",True),"Chat ID: 300")
        self.assertIn("not authorized",access_denied_reply("/allow",None,True).lower())
        self.assertIn("/whoami",access_denied_reply("/help",None,True))
    def test_help(self):
        for command in ("/whoami","/users","/allow","/adduser","/revoke"):
            self.assertIn(command,USER_MANAGEMENT_HELP)
