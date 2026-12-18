import cv2, numpy as np, glob, subprocess, sys
run, ss, crop = sys.argv[1], sys.argv[2], sys.argv[3]
raw=subprocess.run(["ffmpeg","-v","error","-ss",ss,"-i","C:/dev/clipping-biz/campaigns/serhant-insidedeal/source/idp-serhant-release-4k.mp4","-frames:v","1","-vf",crop,"-f","image2pipe","-vcodec","png","-"],capture_output=True).stdout
bg=cv2.imdecode(np.frombuffer(raw,np.uint8),1).astype(np.float32)
tiles=[]
for f in sorted(glob.glob(f'{run}/work/stills/*.png'), key=lambda s: float(s.split('_')[-1][:-4])):
    o=cv2.imread(f,cv2.IMREAD_UNCHANGED).astype(np.float32)
    a=o[...,3:4]/255 if o.shape[2]==4 else np.ones(o.shape[:2]+(1,),np.float32)
    c=(o[...,:3]*a+bg*(1-a)).astype(np.uint8); c=cv2.resize(c,(324,576))
    cv2.putText(c,f.split('_')[-1][:-4],(6,22),cv2.FONT_HERSHEY_SIMPLEX,0.7,(0,255,0),2); tiles.append(c)
while len(tiles)%6: tiles.append(np.zeros_like(tiles[0]))
cv2.imwrite(f'{run}/stills_sheet.jpg',np.vstack([np.hstack(tiles[i:i+6]) for i in range(0,len(tiles),6)]))
