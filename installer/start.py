"""The program behind the icon. PyInstaller makes BusinessFinder.exe from it."""

from business_finder.desktop import main

if __name__ == "__main__":
    main()
