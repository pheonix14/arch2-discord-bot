import time

from engine import Engine


def main() -> None:
    backoff_seconds = 5
    while True:
        engine = Engine()
        try:
            engine.start()
            break
        except (KeyboardInterrupt, SystemExit):
            break
        except Exception as exc:
            engine.logger.error(
                "Bot runtime error: %s. Restarting in %ds...", exc, backoff_seconds
            )
            time.sleep(backoff_seconds)


if __name__ == "__main__":
    main()
