import argparse

from langgraph.types import Command

from .output import md, save, start
from .source import Request


def main():
    p = argparse.ArgumentParser(description="Scout a hiring market")
    p.add_argument("role")
    p.add_argument("location")
    p.add_argument(
        "--source", choices=["snapshot", "jobicy", "adzuna"], default="snapshot"
    )
    p.add_argument("--country", default="us")
    p.add_argument("--currency", default="USD")
    p.add_argument("--seniority", default="")
    p.add_argument("--mode", default="any")
    p.add_argument("--target", type=int, default=20)
    p.add_argument("--model", action="store_true")
    p.add_argument("--out")
    args = vars(p.parse_args())
    use = args.pop("model")
    path = args.pop("out")
    try:
        graph, config, state = start(Request(**args), use)
        while state.get("__interrupt__"):
            q = state["__interrupt__"][0].value
            reply = {k: input(question + " ") for k, question in q.items()}
            state = graph.invoke(Command(resume=reply), config)
        if state.get("stopped"):
            p.error(state["stopped"])
        path = path or "runs/" + config["configurable"]["thread_id"]
        save(state["brief"], path)
        print(md(state["brief"]))
        print("Saved to", path)
    except (EOFError, KeyboardInterrupt):
        p.exit(1, "Cancelled.\n")
    except (ValueError, OSError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
