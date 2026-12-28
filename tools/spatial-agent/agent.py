"""Offline research harness. Run only on a dedicated, idle Linux test worker."""
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
LAB = ROOT.parents[1] / "tests/SpatialLab/bin/Release/net10.0/SpatialLab.dll"
ACTIONS = ("gentle", "moderate", "strong")


def replay(profile, action):
    if action not in (*ACTIONS, "baseline"):
        raise ValueError("Unsupported action")
    result = subprocess.run(["dotnet", str(LAB), "replay", action],
                            input=profile, capture_output=True, check=True, timeout=15)
    return json.loads(result.stdout)


def investigate(profile, choose):
    before = replay(profile, "baseline")
    initial = before["Score"]
    target = initial["Tail"] * .75
    history = []
    best = before
    remaining = list(ACTIONS)
    while remaining:
        action = choose(initial, history, remaining)
        remaining.remove(action)
        trial = replay(profile, action)
        score = trial["Score"]
        history.append([action, score])
        if (score["Attack"] >= .95 * initial["Attack"] > 0 and
                score["Leakage"] <= initial["Leakage"] + .001 and
                abs(score["Tail"] - target) < abs(best["Score"]["Tail"] - target)):
            best = trial
        if len(history) >= 2 and abs(best["Score"]["Tail"] - target) < 1:
            break
    if best is before:
        raise ValueError("No improvement")
    print(json.dumps(history), file=sys.stderr)
    return best["Profile"]


def main():
    if sys.platform != "linux" or len(sys.argv) != 2:
        raise SystemExit("Dedicated Linux lab only. Supply the Qwen GGUF path.")
    profile = sys.stdin.buffer.read(8193)
    if len(profile) > 8192:
        raise ValueError("Oversized profile")
    replay(profile, "baseline")
    import hashlib
    with open(sys.argv[1], "rb") as weights:
        if hashlib.file_digest(weights, "sha256").hexdigest() != "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db":
            raise ValueError("Unexpected Qwen model")
    skills = "\n".join((ROOT / "skills" / name).read_text()
                       for name in ("replay-v1.md", "tune-v1.md"))
    def choose(initial, history, remaining):
        grammar = "root ::= " + " | ".join(map(json.dumps, remaining))
        request = json.dumps(dict(baseline=initial, trials=history, available=remaining))
        prompt = (f"<|im_start|>system\n{skills}<|im_end|>\n"
                  f"<|im_start|>user\n{request}<|im_end|>\n<|im_start|>assistant\n")
        answer = subprocess.run(
            ["llama-cli", "-m", sys.argv[1], "-c", "1536", "-t", "2",
             "-n", "10", "--temp", "0", "--no-conversation", "--no-display-prompt",
             "--no-warmup", "--grammar", grammar, "-p", prompt],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=True)
        value = answer.stdout.replace("[end of text]", "").strip()
        if value not in remaining:
            raise ValueError(f"Unsupported model output: {value[:100]!r}")
        return value

    print(json.dumps(investigate(profile, choose)))


if __name__ == "__main__":
    main()
