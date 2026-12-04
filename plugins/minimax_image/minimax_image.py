import requests

from config import model_conf
from plugins import Event, EventAction, Plugin, register


ENDPOINTS = {
    "global": "https://api.minimax.io/v1/images/generations",
    "cn": "https://api.minimax.cn/v1/images/generations",
}


@register(name="MiniMaxImage", desc="Generate images with MiniMax H3")
class MiniMaxImage(Plugin):
    def __init__(self):
        super().__init__()
        self.handlers[Event.ON_BRIDGE_HANDLE_CONTEXT] = self.handle_image

    def handle_image(self, event):
        if event["args"].get("type") != "IMAGE_CREATE" or not event["context"]:
            return
        settings = model_conf("minimax_image") or {}
        if not settings.get("api_key"):
            return

        event.action = EventAction.BREAK_PASS
        endpoint = ENDPOINTS.get(settings.get("region", "global"))
        if not endpoint:
            event["reply"] = "Set the MiniMax image region to global or cn."
            return
        event["reply"] = self.generate(endpoint, settings, event["context"])

    def generate(self, endpoint, settings, prompt):
        try:
            # A second submission can generate and charge for another image.
            response = requests.post(
                endpoint,
                headers={"Authorization": "Bearer " + settings["api_key"]},
                json={
                    "model": settings.get("model", "MiniMax-H3-Image"),
                    "prompt": prompt,
                    "response_format": "url",
                },
                timeout=(10, 600),
                allow_redirects=False,
            )
        except requests.RequestException:
            return "Could not complete the MiniMax image request."
        try:
            body = response.json()
        except ValueError:
            return "Invalid response from MiniMax image generation."

        if not isinstance(body, dict):
            return "Invalid response from MiniMax image generation."
        error = body.get("error")
        if response.status_code == 200 and isinstance(body.get("data"), list):
            urls = []
            for item in body["data"]:
                if not isinstance(item, dict):
                    continue
                url = item.get("url")
                if item.get("error"):
                    error = item["error"]
                elif isinstance(url, str) and url.startswith(("https://", "http://")):
                    urls.append(url)
            if urls:
                return urls
        if isinstance(error, dict) and error.get("message"):
            return "MiniMax image generation failed: " + str(error["message"])
        return "MiniMax image generation returned no images (HTTP {}).".format(response.status_code)
