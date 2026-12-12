"""Compile production handlers against an in-memory radio and fault-injectable disk."""
import pathlib, subprocess, tempfile
here = pathlib.Path(__file__).resolve().parents[1]
def source(role):
    return here.parent / f"sparklingz-{role}-node/src/modules/sparklingz"
sensor = (source("sensor")/"sensor/Sensor.cpp").read_text()
master = (source("master")/"master/Master.cpp").read_text()
app = (source("master")/"common/App.h").read_text()
def part(s, start, end):
    a = s.index(start)
    return s[a:s.index(end,a)]
with tempfile.TemporaryDirectory() as tmp:
    code = pathlib.Path(tmp)/"pair.cpp"
    code.write_text((here/"tools/pair.cpp.in").read_text()
        .replace("// STORAGE",part(app,"template <class T> bool readFile","static void command"))
        .replace("// MASTER",part(master,"struct Node","static bool number"))
        .replace("// SENSOR",part(sensor,"struct Pending","static U freshGen")
                 +part(sensor,"static void collect","static void boot")))
    exe = pathlib.Path(tmp)/"pair"
    subprocess.run(["g++","-std=c++17","-I",source("sensor")/"common",code,"-lcrypto","-o",exe],check=True)
    subprocess.run([exe],check=True)
