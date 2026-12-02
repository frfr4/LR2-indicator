from pathlib import Path
import shutil,subprocess,sys
sys.path[:0]=['v48','v49','v50']
from rebuild import restore_headers
def restore():
    repo=Path.cwd()
    temp=repo/'restore';temp.mkdir();hdr=restore_headers(repo,temp);root=hdr.parent.parent
    for f in (repo/'v49').glob('*.hpp'):shutil.copyfile(f,hdr/f.name)
    for tag in ('v49','v50'):
        subprocess.run(['git','apply','--ignore-space-change',str(repo/tag/'native.patch')],cwd=root,check=True)
        if tag=='v49':shutil.copyfile(repo/'v49/grip_check.cpp',hdr/'tests/grip_check.cpp')
        else:
            for f in (repo/tag).glob('*.hpp'):shutil.copyfile(f,hdr/f.name)
            shutil.copyfile(repo/tag/'separation_check.cpp',hdr/'tests/separation_check.cpp')
    subprocess.run([sys.executable,str(repo/'v51/install.py')],cwd=root,check=True)
    subprocess.run(['git','apply','--ignore-space-change',str(repo/'v51/render.patch')],cwd=root,check=True)
    subprocess.run([sys.executable,str((repo/'candidate/v52/install.py'))],cwd=root,check=True)
    return hdr
