# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Boot the original Syllable Desktop Preferences panel and verify settings across processes."""
import re
from PIL import Image
from syllable_apps import check
from syllable_compose import verify_buffers
from syllable_desktop import BACKGROUNDS,DESK
from syllable_dock import verify_menu_actions
from syllable_spaces import menu
from syllable_studio import verify_session
from syllable_terminal import Keyboard,drive_session
from syllable_writer import ORACLE as MAIN,check_accounting

ORACLE=MAIN.with_name("preferences.json")
VIEWS={"blue":"Curve.png","dark":"Dark.png","plain":"None"}


def verify_picture(screen,name,folder=DESK):
    """Check all eight band boundaries outside the Dock, desktop icons and pointer."""
    if screen.size!=(800,600) or screen.mode!="RGB":
        raise RuntimeError("wrong scanout format")
    color=(58,110,170)
    if name=="None":
        source=None
    else:
        path=folder/name
        check(path,BACKGROUNDS[name][1])
        with Image.open(path) as image:
            if image.size!=(1024,768) or image.mode not in ("RGB","RGBA"):
                raise RuntimeError("wrong source picture")
            source=image.convert("RGBA")
    pixels=screen.load()
    src=source.load() if source else None
    columns=[(x,(2*x+1)*1024//1600) for x in range(86,800)]
    for y in range(31,600):
        sy=(2*y+1)*768//1200
        for x,sx in columns:
            expected=color
            if src:
                r,g,b,a=src[sx,sy]
                expected=(r,g,b) if a==255 else tuple(
                    (c*a+bg*(255-a)+127)//255 for c,bg in zip((r,g,b),color))
            if pixels[x,y]!=expected:
                raise RuntimeError(f"{name}: unexpected Desktop pixel at {x},{y}")


def exercise(display,expect,capture,serial):
    keys=Keyboard(display)

    def action(fn,pattern):
        mark=len(serial)
        fn()
        expect(pattern,mark)

    def space(name,home):
        action(lambda:keys.tap("f2","alt"),rb"^\[selector\] workspace from=0 to=1")
        verify_picture(capture(name),VIEWS[name])
        action(lambda:keys.tap("f1","alt"),rb"^\[selector\] workspace from=1 to=0")
        capture(home)

    def panel(name):
        action(lambda:display.click(145,345,button="right"),rb"^\[prefs\] ready pid=\d+")
        capture(name)

    def close(name):
        action(lambda:display.click(235,113),rb"^\[session\] reaped DesktopPrefs pid=\d+ exit=0")
        capture(name)

    def apply(encoded,name):
        action(lambda:display.click(365,459),rb"^\[prefs\] committed options="+encoded)
        capture(name)

    capture("desktop")
    space("blue","back")
    panel("prefs")
    display.click(302,223)
    capture("picked")
    for y in (382,404,424): display.click(255,y)
    capture("toggle")
    apply(b"2010","after")
    space("dark","main")
    display.click(445,458)
    capture("undo")
    apply(b"1101","undone")
    display.click(520,458)
    capture("default")
    apply(b"0101","clear")
    space("plain","again")
    display.click(315,225)
    for y in (404,424): display.click(255,y)
    apply(b"2110","set")
    close("gone")
    panel("restore")
    close("closed2")
    action(lambda:display.click(42,220),
           rb"^\[FileBrowser\] layout generation=1 path=/home/guest/Desktop/Work icons=0 error=0")
    capture("work")
    menu(display,expect,capture,serial,186,"quit")


def verify_preferences(trace,pids,live=False):
    owners=[pid for key,pid in pids.items() if key.split(":")[0]=="DesktopPrefs"]
    icons=re.findall(r"^\[AppServer\] window icon pid=(\d+) size=48x48\r?$",trace,re.M)
    if list(map(int,icons))!=owners or any(err in trace for err in (
            "[wallpaper] fallback","[prefs] unresolved","[prefs] open failed","[prefs] desktop busy",
            "[prefs] transaction failed","[prefs] apply failed","[prefs] report failed",
            "Window::SetIcon() failed","[AppServer] rejected","[AppServer] border timeout")):
        raise RuntimeError("failed DesktopPrefs operation or icon registration")
    desktop=pids["Desktop"]
    controller=pids["SyllableSession"]
    def server(value):
        return f"[prefs] AppServer raise={value} supervisor={controller}"
    def load(name):
        return f"[wallpaper] Desktop pid={desktop} image={name} source=1024x768 target=800x600 bands=8"
    records=[s for s in trace.splitlines() if s.startswith(("[prefs]","[wallpaper]"))]
    expected=[server(1),"[prefs] initial options=1101",load("Curve.png")]
    if records[:3]!=expected: raise RuntimeError("wrong Desktop configuration")
    if live: return {"panels":owners,"commits":sum(s.startswith("[prefs] committed ") for s in records)}
    if (len(owners)!=2 or owners[0]==owners[1] or
            trace.count("[FileBrowser] layout generation=1 path=/home/guest/Desktop/Work icons=0 error=0")!=1):
        raise RuntimeError("missing panel reopen or single-click Work")
    expected+=["[prefs] list rows=3 selected=1 image=Curve.png",
               f"[prefs] ready pid={owners[0]} image=Curve.png raise=1 single=0 shadow=1"]
    changes=["2010","1101","0101","2110"]
    for selection,raise_,single,shadow in changes:
        picture=("None","Curve.png","Dark.png")[int(selection)]
        if selection!="0": expected.append(load(picture))
        expected+=[f"[prefs] Desktop image={picture} raise={raise_} single={single} shadow={shadow}",
                   server(raise_),f"[prefs] committed options={selection}{raise_}{single}{shadow}"]
    expected+=["[prefs] list rows=3 selected=2 image=Dark.png",
               f"[prefs] ready pid={owners[1]} image=Dark.png raise=1 single=1 shadow=0"]
    if records!=expected: raise RuntimeError("unexpected settings transaction")
    added=re.findall(r"^\[tasks\] add target=(\d+) visible=1 minimized=0\r?$",trace,re.M)
    removed=re.findall(r"^\[tasks\] remove target=(\d+) visible=0 minimized=0\r?$",trace,re.M)
    if len(added)!=4 or len(set(added))!=4 or sorted(added)!=sorted(removed):
        raise RuntimeError("lost or leaked DesktopPrefs window")
    return {"panels":owners,"changes":changes,"pixelsPerWallpaper":(800-86)*(600-31)}


def check_scanouts(frames,expected):
    pixels={name:obj["rgb"] for name,obj in frames.items()}
    pairs=(("desktop","back"),("prefs","undone"),("after","main"),("clear","again"),
           ("set","restore"),("gone","closed2"))
    if (pixels!=expected or len(pixels)!=22 or len(set(pixels.values()))!=16 or
            any(pixels[a]!=pixels[b] for a,b in pairs)):
        raise RuntimeError("incorrect preference state after Apply, Undo, workspace switch or reopen")


def session(disk,dest,smp,bios,live=False):
    result,trace=drive_session(disk,dest,smp,bios,live,"Preferences (session only)",ORACLE,
                               exercise,check_scanouts,work=True,switcher=True,compose=True,wallpaper=True)
    verify_session(trace,result,live=True)
    check_accounting(result["baseline"],result["final"],live,expected_nodes=0,expected_bytes=0)
    pids=result["pids"]
    result["privateBuffers"]=verify_buffers(trace,pids,live=True)
    result["preferences"]=verify_preferences(trace,pids,live)
    if not live:
        verify_menu_actions(trace,("43534c47",))
        owners=result["preferences"]["panels"]
        expected=[(pids["Terminal"],530,388),*((pid,359,387) for pid in owners),(pids["FileBrowser"],519,421)]
        rasters=re.findall(r"^\[buffer\] private owner=(\d+) size=(\d+)x(\d+) pages=\d+\r?$",trace,re.M)
        if ([tuple(map(int,r)) for r in rasters]!=expected or result["editors"] or
                [(s["keys"],s["signal"]) for s in result["shells"]]!=[(0,1)] or len(pids)!=8):
            raise RuntimeError("unexpected window backing, clients or input in Bash")
    return result



PRESSURE=MAIN.with_name("preferences-pressure.json")


def exercise_pressure(display,expect,capture,serial):
    keys=Keyboard(display)

    def action(fn,pattern,name):
        mark=len(serial)
        fn()
        expect(pattern,mark)
        capture(name)

    def select(y,name,pattern,frame):
        action(lambda:menu(display,expect,capture,serial,y,name,hover=(name=="ask")),pattern,frame)

    display.pointer(0,0)
    capture("desktop")
    action(lambda:display.click(42,220,2),rb"^\[FileBrowser\] layout generation=1 .*Work icons=0 error=0","watch")
    action(lambda:keys.tap("f2","alt"),rb"^\[selector\] workspace from=0 to=1","second")
    select(109,"app",rb"^\[AEdit\] controller=\d+ .*path=\(new\)","fresh")
    keys.line("Across",False)
    capture("dirty")
    action(lambda:display.click(145,345,button="right"),rb"^\[prefs\] ready pid=\d+","prefs")
    display.click(302,223)
    action(lambda:display.click(365,459),rb"^\[prefs\] committed options=2101","dark")
    action(lambda:display.click(489,113),rb"^\[tasks\] update target=\d+ visible=0 minimized=1","min")
    action(lambda:keys.tap("f1","alt"),rb"^\[selector\] workspace from=1 to=0","back")
    action(lambda:display.click(680,550,button="right"),
           rb"^\[spaces\] reveal session=\d+ owner=\d+ from=0 to=1 restore=1 active=1","restored")
    action(lambda:keys.tap("f1","alt"),rb"^\[selector\] workspace from=1 to=0","away")
    select(151,"infoMenu",rb"^\[syllable-label\] paint=","about")
    select(186,"ask",rb"^\[spaces\] reveal session=\d+ owner=\d+ from=0 to=1 restore=0 active=1","held")
    keys.tap("esc")
    capture("recover")
    keys.tap("s","ctrl")
    capture("save")
    action(lambda:keys.line("return.txt"),rb"^\[FileBrowser\] layout generation=2 .*Work icons=1 error=0","saved")
    select(77,"terminal",rb"^\[spaces\] reveal session=\d+ owner=\d+ from=1 to=0 restore=0 active=1","first")
    action(lambda:keys.line("cat Desktop/Work/return.txt; echo"),
           rb"^\[linux-exec\] execve path=/bin/cat transactional commit","cat")
    menu(display,expect,capture,serial,186,"quit")



def verify_pressure(trace,pids,peak):
    if set(pids)!={"SyllableSession","Desktop","Dock","AppServer","DesktopPrefs","AEdit","Terminal",
                  "FileBrowser","About"}:
        raise RuntimeError("expected a single instance of each desktop client")
    panel,editor=pids["DesktopPrefs"],pids["AEdit"]
    request=f"[session] logout requested by Dock pid={pids['Dock']}"
    reveal=f"[spaces] reveal session={pids['SyllableSession']} owner="
    events=["[selector] workspace from=0 to=1","[prefs] committed options=2101",
            f"[selector] minimize owner={panel} next={editor}",
            "[selector] workspace from=1 to=0",
            f"{reveal}{panel} from=0 to=1 restore=1 active=1",
            "[selector] workspace from=1 to=0",
            request,f"[session] logout review editor={editor} ticket=1",
            f"[session] logout cancelled editor={editor} ticket=1",
            f"{reveal}{editor} from=0 to=1 restore=0 active=1",
            f"[AEdit] publish pid={editor} name=return.txt bytes=6 replace=0 error=0",
            f"{reveal}{pids['Terminal']} from=1 to=0 restore=0 active=1",
            request,f"[session] logout review editor={editor} ticket=2",
            f"[session] logout approved editor={editor} ticket=2"]
    prefixes=("[selector] ","[prefs] committed ","[spaces] reveal ","[session] logout ","[AEdit] publish ")
    if ([s for s in trace.splitlines() if s.startswith(prefixes)]!=events or
            trace.count("[FileBrowser] layout generation=2 path=/home/guest/Desktop/Work icons=1 error=0")!=1 or
            "[session] reveal deferred" in trace or peak["objects"]<=56):
        raise RuntimeError("incomplete workspace, logout or shared bitmap pressure proof")
    return events



def check_pressure(frames,expected):
    pixels={k:v["rgb"] for k,v in frames.items()}
    if (pixels!=expected or len(pixels)!=29 or len(set(pixels.values()))!=28 or
            pixels["dark"]!=pixels["restored"]):
        raise RuntimeError("lost menu state or window contents under desktop pressure")


def pressure(disk,dest,smp,bios):
    from syllable_reveal import readback
    dest.mkdir(exist_ok=True)
    result,trace=drive_session(disk,dest,smp,bios,False,"Preferences under load",PRESSURE,
                               exercise_pressure,check_pressure,work=True,post_session=readback,
                               switcher=True,compose=True,wallpaper=True)
    verify_session(trace,result,live=True)
    pids=result["pids"]
    result["privateBuffers"]=verify_buffers(trace,pids,live=True)
    result["preferences"]=verify_preferences(trace,pids,live=True)
    result["transitions"]=verify_pressure(trace,pids,result["sampledHigh"])
    verify_menu_actions(trace,("43534544","43534142","43534c47","4353544d","43534c47"))
    check_accounting(result["baseline"],result["final"],False,expected_nodes=1,expected_bytes=6)
    if (result["privateBuffers"]["pages"]!=836 or result["privateBuffers"]["rasters"]!=5 or
            [(s["keys"],s["signal"]) for s in result["shells"]]!=[(34,1)] or
            [e["path"] for e in result["editors"]]!=["(new)"] or
            trace.count("[linux-exec] execve path=/bin/cat transactional commit")!=1):
        raise RuntimeError("incomplete five-client workload or failed external command")
    return result
