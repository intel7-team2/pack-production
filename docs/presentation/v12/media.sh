#!/usr/bin/env bash
# Drive의 12/22 원본에서 장표용 클립을 다시 만든다.  bash media.sh <원본 폴더> [출력 폴더]
# 얼굴과 장비 주소 스티커가 나오는 구간은 여기 시간 · 자르기 값으로 이미 뺐다. 값을 바꾸면 다시 눈으로 확인한다.
set -e; V=$1; O=${2:-$(dirname "$0")/local/media}; T=$(mktemp -d); mkdir -p "$O"
E="-an -c:v libx264 -preset fast -crf 24 -pix_fmt yuv420p -movflags +faststart -threads 4"; export V O T E
one(){ ffmpeg -v error -y -ss $3 -to $4 -i "$V/$2" -vf "${7:-null},setpts=(PTS-STARTPTS)/$5,fps=30,scale=$6:-2" $E "$O/$1.mp4" </dev/null; }; export -f one
# 이름 원본 시작 끝 배속 가로 [자르기]
xargs -d '\n' -P 6 -I{} bash -c 'one {}' <<L
cover trace_4p_ok.MOV 208 226 1.5 1600
r1 trace_4p_ok.MOV 22 43.5 2 1280
v1pass trace_4p_ok.MOV 127 143 2 1280
v1tile trace_4p_ok.MOV 127 131.8 2 1280
lidA lid_AI_01.MOV 0 7 1 960
lidB lid_AI_02.MOV 0 7.2 1 960
lidC lid_AI_03.MOV 0 7.2 1 960
lidfit lid_coord_01.MOV 3 13.3 1.5 1280
ngskip trace_4p_plusminus_NG.MOV 138 176 4 1280
ngbox trace_4p_plusminus_NG.MOV 180.1 187.2 2 1280
hmi6 trace_6p_OK.MOV 0 6.9 1.3 1196 scale=1280:-2,crop=820:586:150:62
lid6 trace_6p_OK.MOV 250 266 2 1280
box6 trace_6p_OK.MOV 302 314.2 2 1280
re1 trace_4p_retry.MOV 22 40 2 1280
re2 trace_4p_retry.MOV 40 88 6 1280
re3 trace_4p_retry.MOV 98 113 1.5 1280
qr trace_6p_OK.MOV 156.6 173 2 1280
data hub_data_4p_good_NG.mp4 75 300 15 1600 crop=1680:760:120:0
L
# journey: 한 팩을 투입부터 분류까지 (구간 시작 · 배속은 build.js의 cues)
i=0; while read a b s; do i=$((i+1)); ffmpeg -v error -y -ss $a -to $b -i "$V/trace_4p_ok.MOV" -vf "setpts=(PTS-STARTPTS)/$s,fps=30,scale=1600:-2" $E "$T/j$i.mp4" </dev/null; echo "file 'j$i.mp4'" >> "$T/l.txt"; done <<L
5 18 4
18 44 5
44 126 20
127 137 2
150 169 3
175 187 3
195 208 3
208 230 3
L
(cd "$T" && ffmpeg -v error -y -f concat -safe 0 -i l.txt -c copy j.mp4)
ffmpeg -v error -y -i "$T/j.mp4" -filter_complex "[0]split[a][b];[b]crop=580:270:0:70,boxblur=22:3[c];[a][c]overlay=0:70:enable='between(t,9.78,10.13)',trim=0.4:36.4,setpts=PTS-STARTPTS" $E "$O/journey.mp4"
[ -f "$V/demo_v1_phone.mp4" ] && cp "$V/demo_v1_phone.mp4" "$O/demo.mp4"
[ -f "$V/전압측정.mp4" ] && ffmpeg -v error -y -ss 9 -t 10 -i "$V/전압측정.mp4" -vf "crop=600:750:60:440,setpts=PTS/1.5,fps=30,scale=800:-2" $E "$O/voltz.mp4"
ls "$O"
