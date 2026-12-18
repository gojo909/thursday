"""
build_exe.py — package THURSDAY into a single Desktop exe.

Builds ONLY if all three specialist keys are present (or --force):
    GROQ_API_KEY (chat) + OPENAI_API_KEY (clicking) + DEEPSEEK_API_KEY (cursor)

Run:   python build_exe.py            (--force skips the key check)

What it does:
  1. verifies the three keys
  2. converts assets/Thursday_logo.png into the multi-size Thursday_icon.ico
  3. PyInstaller -> dist/Thursday.exe  (one file, no console, code hidden inside)
  4. copies Thursday.exe + settings.json to your Desktop (never .env)
"""
import os, sys, shutil, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)

def step(t): print("\n" + "=" * 62 + f"\n {t}\n" + "=" * 62)

# The normal launcher installs these, but the build script must also work on a
# clean machine.  Several are imported dynamically by the runtime, so checking
# the modules here gives a useful failure point before PyInstaller starts.
BUILD_PACKAGES = {
    "requests": "requests",
    "pyautogui": "pyautogui",
    "PIL": "Pillow",
    "numpy": "numpy",
    "sounddevice": "sounddevice",
    "webview": "pywebview",
    "pyttsx3": "pyttsx3",
    "speech_recognition": "SpeechRecognition",
    "pocketsphinx": "pocketsphinx",
    "dotenv": "python-dotenv",
}

missing_packages = []
for module, package in BUILD_PACKAGES.items():
    try:
        __import__(module)
    except Exception:
        missing_packages.append(package)
if missing_packages:
    step("0. INSTALL BUILD DEPENDENCIES")
    print("  installing:", ", ".join(missing_packages))
    subprocess.check_call([sys.executable, "-m", "pip", "install",
                           "--disable-pip-version-check", *missing_packages])

# 1 ------------------------------------------------ keys
step("1. PROVIDER KEYS")
sys.path.insert(0, HERE)
import agent
agent.load_keys()
need = ["groq", "openai", "deepseek"]
missing = [p for p in need if p not in agent.KEYS]
if missing and "--force" not in sys.argv:
    sys.exit(f"Missing keys: {missing}\nSet GROQ_API_KEY, OPENAI_API_KEY, and "
             "DEEPSEEK_API_KEY in .env first,\nor run: "
             "python build_exe.py --force")
print("  providers:", list(agent.KEYS))

# 2 ------------------------------------------------ icon
from PIL import Image

ICON_SOURCE = os.path.join(HERE, "assets", "Thursday_logo.png")
ICON_PATH = os.path.join(HERE, "Thursday_icon.ico")

def make_app_icon(path):
    if not os.path.isfile(ICON_SOURCE):
        sys.exit(f"Missing application icon: {ICON_SOURCE}")
    img = Image.open(ICON_SOURCE).convert("RGBA")
    # Windows expects a square ICO; preserve the uploaded artwork while
    # fitting it into the largest supported icon canvas.
    canvas = Image.new("RGBA", (256, 256), (0, 0, 0, 255))
    resample = getattr(Image, "Resampling", Image).LANCZOS
    img.thumbnail((256, 256), resample)
    canvas.alpha_composite(img, ((256 - img.width) // 2, (256 - img.height) // 2))
    canvas.save(path, format="ICO", sizes=[(256, 256), (128, 128), (64, 64),
                                            (48, 48), (32, 32), (16, 16)])

make_app_icon(ICON_PATH)
print("Saved", ICON_PATH)

# 3 ------------------------------------------------ pyinstaller
step("3. PYINSTALLER BUILD")
try:
    import PyInstaller  # noqa
except ImportError:
    print("  installing pyinstaller…")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])

hidden_imports = [
    # These modules are loaded by name at runtime in voice.py/server.py, so
    # PyInstaller cannot reliably discover them from the normal import graph.
    "requests", "pyautogui", "PIL", "numpy", "sounddevice",
    "speech_recognition", "pocketsphinx", "pyttsx3", "pyttsx3.drivers",
    "pyttsx3.drivers.sapi5", "comtypes", "comtypes.client",
]

cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
       "--onefile", "--windowed", "--name", "Thursday",
       "--icon", ICON_PATH,
       "--add-data", f"ui{os.pathsep}ui",
       "--add-data", f"assets{os.pathsep}assets",
       "--collect-all", "webview",
       "--collect-all", "sounddevice",
       "--collect-all", "pocketsphinx",
       "--collect-all", "pyttsx3",
       "--collect-all", "comtypes",
       "--hidden-import", "webview.platforms.winforms",
       "--hidden-import", "webview.platforms.edgechromium",
       "server.py"]
for module in hidden_imports:
    cmd.extend(["--hidden-import", module])
print("  ", " ".join(cmd))
subprocess.check_call(cmd)

# 4 ------------------------------------------------ deploy to desktop
step("4. DEPLOY TO DESKTOP")
desktop = os.path.join(os.path.expanduser("~"), "Desktop")
if not os.path.isdir(desktop):
    desktop = os.path.join(os.path.expanduser("~"), "OneDrive", "Desktop")
src = os.path.join(HERE, "dist", "Thursday.exe")
if not os.path.isfile(src):
    sys.exit("build failed — dist/Thursday.exe not found")
shutil.copy2(src, os.path.join(desktop, "Thursday.exe"))
print("  copied ->", os.path.join(desktop, "Thursday.exe"))

for f in ("settings.json",):
    if os.path.isfile(f):
        shutil.copy2(f, desktop)
        print("  copied config ->", f)
print("  .env is NOT copied: keys entered in Settings live DPAPI-encrypted in settings.json.")

# Older builds created a second desktop item named THURSDAY.lnk. Remove only
# that exact legacy shortcut, then leave the single executable as the launcher.
legacy_shortcut = os.path.join(desktop, "THURSDAY.lnk")
if os.path.isfile(legacy_shortcut):
    os.remove(legacy_shortcut)
    print("  removed legacy shortcut ->", legacy_shortcut)

step("DONE")
print("  Double-click Thursday.exe on your Desktop.")
print("  First launch takes a few seconds (one-file exe unpacks itself).")
print("  settings.json (copied, DPAPI-protected) holds the keys you entered in Settings.")
print("  If you keep keys in .env instead, copy it next to the exe yourself.")
