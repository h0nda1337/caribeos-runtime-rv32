# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause
"""Desktop Preferences: provenance, transactions and scanout guards."""
import json
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
with patch.object(sys,"path",[str(ROOT/"scripts"),*sys.path]):
    import syllable_preferences as p
    from syllable_apps import PATCHES,sha
    from syllable_desktop import WALLPAPERS,preferences_inputs,component_prefix
    runner=runpy.run_path(str(ROOT/"scripts/test-syllable-desktop.py"))

PIDS={"SyllableSession":3,"Desktop":6,"DesktopPrefs":9,"DesktopPrefs:10":10}


def trace():
    records=["[prefs] AppServer raise=1 supervisor=3","[prefs] initial options=1101",
             "[wallpaper] Desktop pid=6 image=Curve.png source=1024x768 target=800x600 bands=8",
             "[tasks] add target=11 visible=1 minimized=0",
             "[tasks] add target=12 visible=1 minimized=0",
             "[AppServer] window icon pid=9 size=48x48",
             "[prefs] list rows=3 selected=1 image=Curve.png",
             "[prefs] ready pid=9 image=Curve.png raise=1 single=0 shadow=1"]
    for name,code in (("Dark.png","2010"),("Curve.png","1101"),("None","0101"),("Dark.png","2110")):
        if name!="None": records.append(f"[wallpaper] Desktop pid=6 image={name} source=1024x768 target=800x600 bands=8")
        records.extend((f"[prefs] Desktop image={name} raise={code[1]} single={code[2]} shadow={code[3]}",
                        f"[prefs] AppServer raise={code[1]} supervisor=3",f"[prefs] committed options={code}"))
    records.extend(("[tasks] remove target=12 visible=0 minimized=0",
                    "[tasks] add target=13 visible=1 minimized=0",
                    "[AppServer] window icon pid=10 size=48x48",
                    "[prefs] list rows=3 selected=2 image=Dark.png",
                    "[prefs] ready pid=10 image=Dark.png raise=1 single=1 shadow=0",
                    "[tasks] remove target=13 visible=0 minimized=0",
                    "[tasks] add target=14 visible=1 minimized=0",
                    "[FileBrowser] layout generation=1 path=/home/guest/Desktop/Work icons=0 error=0",
                    "[tasks] remove target=14 visible=0 minimized=0",
                    "[tasks] remove target=11 visible=0 minimized=0"))
    return "\r\n".join(records)


class Preferences(unittest.TestCase):
    def test_pressure_restore_and_hover(self):
        expected=json.loads(p.PRESSURE.read_text())["sha256"]
        frames={key:{"rgb":value} for key,value in expected.items()}
        p.check_pressure(frames,expected)
        for key,other in (("restored","min"),("hover47","hover109"),("cat","first")):
            with self.assertRaises(RuntimeError):
                p.check_pressure({**frames,key:frames[other]},expected)
        with self.assertRaises(RuntimeError):
            p.check_pressure({**frames,"restored":frames["min"]},
                             {**expected,"restored":expected["min"]})

    def test_missing_or_stale_ack(self):
        serial=trace()
        self.assertEqual(p.verify_preferences(serial,PIDS)["changes"],["2010","1101","0101","2110"])
        for old,new in (("supervisor=3","supervisor=5"),("options=2010","options=2110"),
                        ("ready pid=10","ready pid=9"),("icon pid=9","icon pid=10"),
                        ("rows=3","rows=2"),("bands=8","bands=7"),("icons=0","icons=1"),
                        ("remove target=13","remove target=11"),("shadow=1","shadow=0")):
            with self.subTest(old=old),self.assertRaises(RuntimeError):
                p.verify_preferences(serial.replace(old,new,1),PIDS)
        for line in ("[prefs] transaction failed stage=2","[wallpaper] fallback","[AppServer] rejected icon",
                     "[prefs] apply failed","Error: Window::SetIcon() failed"):
            with self.subTest(extra=line),self.assertRaises(RuntimeError):
                p.verify_preferences(serial+"\r\n"+line,PIDS,live=True)

    def test_picture_and_restore(self):
        pixels=json.loads(p.ORACLE.read_text())["sha256"]
        def verify(values):
            p.check_scanouts({k:dict(rgb=v) for k,v in values.items()},values)
        verify(pixels)
        for key in ("after","undone","restore","again","gone","blue"):
            with self.subTest(frame=key),self.assertRaises(RuntimeError):
                verify({**pixels,key:pixels["dark"]})
        screen=p.Image.new("RGB",(800,600),(58,110,170))
        p.verify_picture(screen,"None")
        for point in ((86,31),(231,75),(323,150),(799,599)):
            with self.subTest(point=point),self.assertRaises(RuntimeError):
                wrong=screen.copy()
                wrong.putpixel(point,(0,0,0))
                p.verify_picture(wrong,"None")

    def test_provenance(self):
        self.assertTrue(component_prefix("prefs").endswith("/Preferences/Desktop/"))
        self.assertNotEqual(component_prefix("prefs"),component_prefix("desktop"))
        self.assertEqual(runner["profile_name"](["--preferences","--live"]),"preferences")
        sources={WALLPAPERS+path:h for path,h in p.BACKGROUNDS.values()}
        images={name:h for name,(_,h) in p.BACKGROUNDS.items()}
        images["DesktopPrefs-session.elf"]="present"
        units={name:dict(objectSha256="present") for name in (
            "session/prefs/Prefs.cpp","session/prefs/window.cpp","session/desktop/desktop.cpp",
            "session/gui/checkbox.cpp","session/gui/listview.cpp","session/gui/button.cpp",
            "session/storage/directory.cpp","native/caribe_wallpaper.cpp","native/caribe_directory_fd.cpp")}
        data=dict(patches={k:sha(PATCHES/k) for k in ("desktop-wallpaper.patch","desktop-stripes.patch",
                                                      "desktop-preferences.patch")},
                  preferencesInputs=preferences_inputs(),images=images,sources=sources,units=units)
        verify=runner["build_receipt"]
        with self.assertRaisesRegex(RuntimeError,"unverified AppServer"):
            verify(data,"preferences")
        for section,items in data.items():
            for name in items:
                stale={**data,section:{k:v for k,v in items.items() if k!=name}}
                with self.subTest(item=name),self.assertRaisesRegex(RuntimeError,"unverified DesktopPrefs"):
                    verify(stale,"preferences")


if __name__=="__main__":
    unittest.main()
