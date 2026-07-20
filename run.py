# -*- coding: utf-8 -*-
"""Entry point: with no arguments it opens the control panel; with --bot it runs
only the bot engine."""
import sys


def main():
    if "--bot" in sys.argv:
        import bot_core
        bot_core.run()
    else:
        import app_gui
        app_gui.run()


if __name__ == "__main__":
    main()
