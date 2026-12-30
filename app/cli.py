import argparse
import os
import socket

from app import feedback, sample, store


def local_address():
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("10.255.255.255", 1))
        return probe.getsockname()[0]
    except OSError:
        return "your-mac-ip"
    finally:
        probe.close()


def serve(share, port):
    import uvicorn

    host = "0.0.0.0" if share else "127.0.0.1"
    if share:
        os.environ["EXAM_SHARE"] = "1"
        print(f"Classmates on the same Wi-Fi: http://{local_address()}:{port}")
        print("They can view, quiz and send feedback. They cannot upload or edit.")
    else:
        print(f"Open http://127.0.0.1:{port}")
    uvicorn.run("app.server:app", host=host, port=port, access_log=False)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("serve", "share"):
        commands.add_parser(name).add_argument("--port", type=int, default=8000)
    commands.add_parser("sample")
    reader = commands.add_parser("read")
    reader.add_argument("subject")
    reader.add_argument("--force", action="store_true")
    commands.add_parser("feedback")
    args = parser.parse_args(argv)
    if args.command in ("serve", "share"):
        serve(args.command == "share", args.port)
    elif args.command == "sample":
        sample.create()
        state = store.read_folder(sample.SLUG, force=True)
        print(f"Synthetic sample ready: {len(state['questions'])} questions read")
    elif args.command == "read":
        state = store.read_folder(args.subject, args.force)
        flagged = sum(bool(store.flags(q)) for q in state["questions"])
        print(f"{len(state['questions'])} questions, {flagged} to check, {len(state['units'])} units")
        for problem in state["problems"]:
            print("!", problem)
    else:
        items = feedback.entries()
        print(f"{len(items)} feedback entries")
        for item in items:
            print(f"{item['date']}  {item['rating']}/5  {item['useful']:6}  {item['comment']}")


if __name__ == "__main__":
    main()
