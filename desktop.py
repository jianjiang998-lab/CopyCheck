"""Entry point for the standalone desktop bundles."""

import sys

from copycheck.gui import QApplication, QTimer, Window, configure, main


def smoke_test():
    app = QApplication(["CopyCheck", "-platform", "offscreen"])
    configure(app)
    window = Window()
    window.show()
    window.try_example()

    def check():
        result = window.result
        passed = result and result.counts == {"same": 3, "missing": 2, "extra": 2, "changed": 1}
        window.close()
        app.exit(0 if passed else 1)

    window.worker.finished.connect(check)
    QTimer.singleShot(30000, lambda: app.exit(1))
    return app.exec()


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(smoke_test())
    main()
