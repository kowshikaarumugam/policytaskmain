import unittest
from dataclasses import FrozenInstanceError

from app.config import DEV_ONLY_SECRET, load_settings
from app.ports import ChatModel, Completion, Embedder


class FakeChatModel:
    name = "fake-chat"

    def complete(self, system: str, user: str) -> Completion:
        return Completion(text=f"{system}:{user}", input_tokens=2, output_tokens=3, model=self.name)


class FakeEmbedder:
    name = "fake-embedder"
    min_similarity = 0.25

    def embed(self, texts: list[str], kind: str) -> list[list[float]]:
        return [[float(len(t))] for t in texts]


class DomainConfigAndPortsTest(unittest.TestCase):
    def test_dev_defaults_load_and_settings_is_frozen(self) -> None:
        settings = load_settings({})
        self.assertFalse(settings.is_prod)
        self.assertEqual(settings.secret_key, DEV_ONLY_SECRET)
        self.assertEqual(settings.llm_provider, "offline")
        with self.assertRaises(FrozenInstanceError):
            settings.env = "prod"  # type: ignore[misc]

    def test_production_refuses_a_weak_secret(self) -> None:
        with self.assertRaises(ValueError):
            load_settings({"ENV": "prod", "SECRET_KEY": DEV_ONLY_SECRET})
        with self.assertRaises(ValueError):
            load_settings({"ENV": "production", "SECRET_KEY": "too-short"})

        valid = load_settings({
            "ENV": "prod",
            "SECRET_KEY": "a-very-strong-production-secret-at-least-32-chars",
        })
        self.assertTrue(valid.is_prod)

    def test_real_provider_refuses_missing_api_key(self) -> None:
        with self.assertRaises(ValueError):
            load_settings({"LLM_PROVIDER": "gemini", "LLM_API_KEY": ""})
        with self.assertRaises(ValueError):
            load_settings({"EMBEDDING_PROVIDER": "gemini"})

        ok = load_settings({"LLM_PROVIDER": "gemini", "LLM_API_KEY": "test-key"})
        self.assertEqual(ok.llm_provider, "gemini")

    def test_ports_protocols_match_adapters(self) -> None:
        chat = FakeChatModel()
        embedder = FakeEmbedder()
        self.assertIsInstance(chat, ChatModel)
        self.assertIsInstance(embedder, Embedder)
        self.assertEqual(chat.complete("sys", "hi").text, "sys:hi")
        self.assertEqual(embedder.embed(["abc"], "query"), [[3.0]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
