"""Check the two repository plugins against source skills and shared templates."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/game-ui-studio-sync"))
import studio


def main():
    core = studio.skills(ROOT / "skills")
    drift = []
    for host in studio.HOSTS:
        path = ROOT / "plugins" / host / studio.APP
        actual = studio.snapshot(path, source=True)
        expected, _ = studio.compose(host, actual, core)
        changed = sorted(k for k in set(expected) | set(actual) if actual.get(k) != expected.get(k))
        if changed:
            drift.extend(f"{host}: {k}" for k in changed)
        else:
            studio.validate(path, host, core)
    if drift:
        raise SystemExit("插件与技能或模板不一致\n" + "\n".join(drift))


if __name__ == "__main__":
    main()
