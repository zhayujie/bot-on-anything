import unittest
from unittest.mock import patch

import requests

import config


class MiniMaxImageTest(unittest.TestCase):
    def setUp(self):
        self.settings = {"api_key": "test-key"}
        configuration = {
            "model": {"type": "chat", "minimax_image": self.settings},
            "channel": {"dingtalk": {"image_create_prefix": ["draw"]}},
        }
        config_patch = patch.object(config, "config", configuration)
        config_patch.start()
        self.addCleanup(config_patch.stop)
        from channel.dingtalk.dingtalk_channel import DingTalkChannel
        self.channel = DingTalkChannel()

    def send(self, text):
        return self.channel.handle({
            "text": {"content": text},
            "conversationId": "room",
            "senderId": "user",
        })

    @patch("requests.post")
    def test_image_command(self, post):
        post.return_value.status_code = 200
        post.return_value.json.return_value = {"data": [{"url": "https://example.com/image.jpg"}]}
        self.assertEqual(self.send("draw a lighthouse"), ["https://example.com/image.jpg"])
        post.assert_called_once_with(
            "https://api.minimax.io/v1/images/generations",
            headers={"Authorization": "Bearer test-key"},
            json={"model": "MiniMax-H3-Image", "prompt": "a lighthouse", "response_format": "url"},
            timeout=(10, 600),
            allow_redirects=False,
        )

    @patch("requests.post")
    def test_regional_highspeed_partial_response(self, post):
        self.settings.update(region="cn", model="MiniMax-H3-Image-Highspeed")
        post.return_value.status_code = 200
        post.return_value.json.return_value = {"data": [
            {"error": {"code": "1027", "message": "output image failed content safety check"}},
            {"url": "https://example.com/second.jpg"},
        ]}
        self.assertEqual(self.send("draw a map"), ["https://example.com/second.jpg"])
        self.assertEqual(post.call_args[0][0], "https://api.minimax.cn/v1/images/generations")
        self.assertEqual(post.call_args[1]["json"]["model"], "MiniMax-H3-Image-Highspeed")
        post.assert_called_once()

    @patch("requests.post")
    def test_error_response(self, post):
        post.return_value.status_code = 422
        post.return_value.json.return_value = {
            "type": "error",
            "error": {"type": "unprocessable_entity_error", "message": "no image generated"},
            "data": [{"error": {"code": "1027", "message": "output image failed content safety check"}}],
        }
        self.assertIn("no image generated", self.send("draw a map"))
        post.assert_called_once()

    @patch("requests.post", side_effect=requests.Timeout)
    def test_timeout(self, post):
        self.assertIn("Could not complete", self.send("draw a map"))
        post.assert_called_once()

    @patch("requests.post")
    @patch("model.model_factory.create_bot")
    def test_existing_model_routing(self, create_bot, post):
        chat = create_bot.return_value
        chat.reply.return_value = "hello"
        self.assertEqual(self.send("hello"), "hello")
        self.settings.clear()
        chat.reply.return_value = ["previous-image"]
        self.assertEqual(self.send("draw a map"), ["previous-image"])
        self.assertEqual(create_bot.call_count, 2)
        self.assertEqual(chat.reply.call_args[0][0], "a map")
        self.assertEqual(chat.reply.call_args[0][1]["type"], "IMAGE_CREATE")
        post.assert_not_called()
