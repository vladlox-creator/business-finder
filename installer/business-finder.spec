# Build the program with its own Python: pyinstaller installer/business-finder.spec
import re
from importlib.metadata import requires

from PyInstaller.utils.hooks import collect_data_files, copy_metadata

icon = "../business_finder/static/icon.ico"
packages = ["business-finder"]
for line in requires("business-finder"):
    packages.append(re.match(r"[\w.-]+", line)[0])

data = collect_data_files("business_finder")
for package in packages:
    data += copy_metadata(package, recursive=True)  # the licenses are in there

program = Analysis(["start.py"], datas=data, excludes=["tkinter", "pytest"])
start = EXE(
    PYZ(program.pure),
    program.scripts,
    exclude_binaries=True,
    name="BusinessFinder",
    icon=icon,
    console=False,
    upx=False,  # packed programs look suspicious to virus scanners
)
COLLECT(start, program.binaries, program.datas, name="BusinessFinder", upx=False)
