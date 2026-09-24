"""ResumeBench command-line entry point."""

from resumebench.cli import build_parser, main


if __name__ == "__main__":
    parser = build_parser()
    raise SystemExit(main(parser.parse_args(), parser))
