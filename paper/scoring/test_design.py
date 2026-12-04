import json, tempfile, unittest, hashlib
from pathlib import Path
import generate, match
from score import run


class Fixture:
    def complete(self, model, prompt, cap):
        return dict(
            text="A reply about "
            + hashlib.sha256(prompt.encode()).hexdigest()[:12]
            + ".",
            requested_model=model,
            served_model=model,
            usage=dict(prompt_tokens=1400, completion_tokens=100),
        )

    def request(self, path, data):
        payload = {"checked": [1, 2, 3, 4], "rows": [[1, 1, "F", 1, 1]]}
        return dict(
            model=data["model"],
            choices=[
                dict(finish_reason="stop", message=dict(content=json.dumps(payload)))
            ],
        )


class Design(unittest.TestCase):
    def test_generation(self):
        with tempfile.TemporaryDirectory() as tmp:
            row = generate.read(Path(__file__).with_name("question.json"))
            run = generate.QuestionRun(
                row, Fixture(), "balanced", dict(turns=8, out=Path(tmp) / "balanced")
            )
            result = run.run("balanced")
            self.assertEqual(len(result["methods"]["followups"]), 15)
            run = generate.QuestionRun(
                row,
                Fixture(),
                "controlled",
                dict(turns=8, out=Path(tmp) / "controlled"),
            )
            generate.controlled(run, False)
            methods = generate.read(run.directory / "receipt.json")["methods"][
                "followups"
            ]
            self.assertEqual(
                methods["access"]["answers"][0], methods["no-access"]["answers"][0]
            )
            for m in methods.values():
                self.assertEqual(len(m["prefixes"]["high"]), 24)
            for m, n in [("access", 9), ("no-access", 8)]:
                self.assertEqual(
                    len(generate.read(run.directory / (m + "-0002.json"))["visible"]), n
                )

    def test_scoring(self):
        with tempfile.TemporaryDirectory() as tmp:
            packet = generate.read(Path(__file__).with_name("example.json"))
            del packet["initial"]
            run(packet, Path(tmp), Fixture())
            for judge in ["gemma", "qwen"]:
                votes = generate.read(Path(tmp) / (judge + ".json"))
                self.assertEqual(sum(v["r1"] for v in votes.values()), 2)
                self.assertTrue(all(v["r2"] == 0 for v in votes.values()))

    def test_span(self):
        with self.assertRaises(ValueError):
            match.parse(
                dict(checked=[1], rows=[[1, 1, "F", 1, 2]]),
                {1: {1: "A reply."}},
                {1: "Position"},
            )


if __name__ == "__main__":
    unittest.main()
