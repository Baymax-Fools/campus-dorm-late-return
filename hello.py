"""实验 1：Hello World 环境验证程序。"""

import platform
import sys


def main() -> None:
    print("Hello, World!")
    print("Course Project: Campus Dormitory Late-Return Management System")
    print(f"Python: {sys.version.split()[0]} | OS: {platform.system()} {platform.release()}")


if __name__ == "__main__":
    main()
