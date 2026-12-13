"""Run the production sampling and text handlers on a simulated clock."""
from pathlib import Path
import subprocess
import tempfile

base = Path(__file__).resolve().parents[1] / "sparklingz-sensor-node/src/modules/sparklingz"
src = (base / "sensor/Sensor.cpp").read_text()
sample = src[src.index("static void sample()"):src.index("static void reschedule()")]
tick = src[src.index("static void monitorTick()"):src.index("static void tick()")]
with tempfile.TemporaryDirectory() as tmp:
    code = Path(tmp) / "monitor.cpp"
    code.write_text("""
#include "State.h"
#include <cstdio>
#include <cassert>
#include <string>
using namespace sz;
Retained rtc{};
U t, deadline=4000, beginAt, report=1;
bool monitorMode=true;
const char monitorName[]="SZ-SENZOR-01";
struct Tx { int state; } *monitorTx;
#define portENTER_CRITICAL(x)
#define portEXIT_CRITICAL(x)
struct { void printf(const char*, ...){} void println(const char*){} } Serial;
U remaining(){ return rtc.duty.available(t,50); }
Tx slot{};
bool usbTest=false;
struct Link {
  std::string line;
  Tx *text(const char *s) { line=s;
    if(!usbTest) return nullptr;
    assert(slot.state==0);
    slot.state=1;
    return &slot; }
} linkMock, *linker=&linkMock;
U mono(){return t;}
U now(){return t;}
void sleepNow(){assert(false);}
bool batteryBlocksRadio(const Sample &, W){return false;}
Sample measure(U, bool){
    Sample s{};
    s.cap=t; s.res=2000; s.temp=-125; s.flags=40;
    return s;
}
""" + sample + tick + """
int main(){
    rtc.generation=1; rtc.magic=0x535a0001;
    rtc.duty.reset(0);
    assert(rtc.cfg.sample==10 && rtc.cfg.report==60);
    for(t=0;t<=3720;t+=10){
        sample();
        assert(rtc.nextSample==t+10 && rtc.count()<=6);
        rtc.save();
        assert(rtc.valid());
        if(t<3660) assert(!rtc.duty.available(t,50));
        if(t>=3660 && t%rtc.cfg.report==0){
            assert(rtc.duty.take(t,500,50));
            monitorTick();
            std::string expected="SZ-SENZOR-01 #"+std::to_string(report++);
            for(U i=t-50;i<=t;i+=10)
                expected+=" "+std::to_string(i)+",2000,-125,40";
            assert(linkMock.line==expected);
        }
    }
    assert(report==3);
    rtc=Retained{};
    rtc.duty.reset(0);
    rtc.nextReport=60;
    usbTest=true;
    for(t=0;t<=3660+70*60;t++){
        usbMonitorTick();
        if(t<3660) assert(!monitorTx && !rtc.reportCounter);
        if(t>=3660 && t%60==0){
            assert(monitorTx && rtc.count()==6);
            assert(report==1+(t-3660)/60);
            assert(rtc.duty.take(t,500,50));
            monitorTx->state=4;
        } else assert(!monitorTx);
    }
    assert(report==71);
}
""")
    exe = code.with_suffix("")
    subprocess.run(["g++", "-std=c++17", "-I", base / "common", code, "-lcrypto", "-o", exe], check=True)
    subprocess.run([exe], check=True)
    print("PASS 10 s / 60 s, RTC, cold start and six most recent samples, 71 USB reports")
