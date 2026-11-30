import subprocess, os

# Remove old bat if present
old_bat = r"C:\Users\Dev\Documents\SynthScan\Start_StarScan.bat"
if os.path.exists(old_bat):
    os.remove(old_bat)

native_exe = r"C:\Users\Dev\Documents\SynthScan\dist\native\SynthScan.exe"
target = native_exe if os.path.isfile(native_exe) else r"C:\Users\Dev\Documents\SynthScan\Start_SynthScan.bat"
workdir = os.path.dirname(target)

ps = f"""
$ws = New-Object -ComObject WScript.Shell
$desktop = [System.Environment]::GetFolderPath('Desktop')
$s = $ws.CreateShortcut([System.IO.Path]::Combine($desktop, 'SynthScan.lnk'))
$s.TargetPath = '{target}'
$s.WorkingDirectory = '{workdir}'
$s.IconLocation = 'C:\\Users\\Dev\\Documents\\SynthScan\\assets\\branding\\SynthScan-Blue.ico,0'
$s.Description = 'SynthScan - Star Citizen Companion & Mining Overlay'
$s.Save()
"""
res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
print("Desktop shortcut SynthScan.lnk return code:", res.returncode)
