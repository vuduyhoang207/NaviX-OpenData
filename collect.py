"""Convert the open Vietnam OSM extract to a car-only ODbL data package."""
import osmium as o, base64, struct, math, json, re, time
points=[]; cameras=[]; limits=[]; turns={}
for r in o.FileProcessor('vn.pbf',o.osm.RELATION).with_filter(o.filter.TagFilter(('type','restriction'))):
    if any(k in r.tags for k in ('restriction','restriction:motorcar','restriction:motor_vehicle','restriction:conditional','restriction:motorcar:conditional','restriction:motor_vehicle:conditional')) and not r.tags.get('except'):
        for m in r.members:
            if m.type=='n' and m.role=='via':turns.setdefault(m.ref,[]).append(dict(r.tags))
def add(lat,lon,label,h=(127,0,1440)):
    points.append(dict(y=round(lat*1e6),x=round(lon*1e6),mask=1,label=label,h=h))
def hours(text):
    days='Mo Tu We Th Fr Sa Su'.split()
    for item in text.split(';'):
        spans=re.fullmatch(r'no\s*@\s*\(((?:[A-Za-z-]+ )?)([0-9:, -]+)\)',item.strip())
        if spans and ',' in spans[2]:
            for span in spans[2].split(','):yield from hours('no @ ('+spans[1]+span.strip()+')')
            continue
        m=re.fullmatch(r'no\s*@\s*\((?:(\w\w)(?:-(\w\w))? )?(\d\d?):(\d\d)-(\d\d?):(\d\d)\)',item.strip())
        if not m:continue
        a,b,i,j,k,l=m.groups()
        if a and (a not in days or (b or a) not in days):continue
        mask=127 if not a else sum(1<<d for d in range(days.index(a),days.index(b or a)+1))
        start,end=int(i)*60+int(j),int(k)*60+int(l)
        if mask and 0<=start<end<=1440: yield (mask,start,end)
def speed(t,side):
    if t.get('oneway') in (('yes','true','1') if side=='backward' else ('-1',)):return 0
    for key in ('maxspeed:motorcar','maxspeed:motor_vehicle','maxspeed'):
        if any(k in t for k in [key+':conditional',key+':lanes',key+':'+side+':conditional']): return 0
        value=t.get(key+':'+side,t.get(key))
        if value:
            v=value.removesuffix('km/h').strip()
            return int(v) if v.isdecimal() and 5<=int(v)<=130 else 0
    return 0
for n in o.FileProcessor('vn.pbf',o.osm.NODE).with_filter(o.filter.IdFilter(turns.keys())):
    for tags in turns[n.id]:
        for k,v in tags.items():
            if k in ('restriction','restriction:motor_vehicle','restriction:motorcar'): add(n.location.lat,n.location.lon,'Có giới hạn hướng rẽ')
            elif k in ('restriction:conditional','restriction:motor_vehicle:conditional','restriction:motorcar:conditional') and '@' in v:
                for h in hours('no @'+v.split('@',1)[1]):add(n.location.lat,n.location.lon,'Có giới hạn hướng rẽ theo giờ',h)
for n in o.FileProcessor('vn.pbf',o.osm.NODE).with_filter(o.filter.KeyFilter('highway','enforcement','barrier','surveillance:type','surveillance:zone','man_made','traffic_signals','crossing')):
    t=n.tags

    if t.get('barrier')=='toll_booth' or t.get('highway')=='toll_gantry':add(n.location.lat,n.location.lon,'Trạm thu phí')
    if t.get('highway')=='speed_camera' or t.get('enforcement')=='maxspeed':label='Camera tốc độ'
    elif t.get('enforcement')=='traffic_signals':label='Camera tín hiệu đèn'
    elif t.get('surveillance:type')=='ALPR':label='Camera biển số'
    elif t.get('surveillance:zone')=='traffic':label='Camera giao thông'
    else:continue
    cameras.append(dict(id=n.id,lat=n.location.lat,lon=n.location.lon,label=label))
for w in o.FileProcessor('vn.pbf').with_locations('sparse_mem_array').with_filter(o.filter.EntityFilter(o.osm.WAY)).with_filter(o.filter.KeyFilter('highway')):
    t=dict(w.tags)
    if t['highway'].split('_')[0] not in 'motorway trunk primary secondary tertiary unclassified residential living service road'.split():continue
    labels=set()
    for k,v in t.items():
        if k.startswith('parking:') and v in ['no_parking','no_stopping']:labels.add(('Cấm đỗ' if v=='no_parking' else 'Cấm dừng đỗ',(127,0,1440)))
        if k.startswith('overtaking') and v=='no':labels.add(('Cấm vượt',(127,0,1440)))
    for key in ('motorcar','motor_vehicle','vehicle','access'):
        if key+':conditional' in t:
            for h in hours(t[key+':conditional']):labels.add(('Đường cấm theo giờ',h))
            break
        if key in t:
            if t[key]=='no' and t['highway']!='service':labels.add(('Đường cấm ô tô',(127,0,1440)))
            break
    f,b=speed(t,'forward'),speed(t,'backward')
    if not (labels or f or b):continue
    prev=last=None
    for p in w.nodes:
        if not p.location.valid():prev=None;continue
        y,x=round(p.location.lat*1e6),round(p.location.lon*1e6)
        if labels and (not last or math.dist(last,(y,x))>700):
            for label,h in labels:add(y/1e6,x/1e6,label,h)
            last=(y,x)
        if prev and (f or b):
            count=math.ceil(math.dist(prev,(y,x))/1200)
            a,c=prev
            for i in range(1,count+1):
                ny,nx=round(prev[0]+(y-prev[0])*i/count),round(prev[1]+(x-prev[1])*i/count)
                limits.append((a,c,ny,nx,f,b,0,0));a,c=ny,nx
        prev=(y,x)
print(len(points),len(cameras),len(limits))
assert len(points)>15000 and len(cameras)>35 and len(limits)>350000
binary=b''.join(struct.pack('<4i4B',*r) for r in sorted(limits))
json.dump(dict(stamp=int(time.time()),points=points,cameras=cameras,speeds=base64.b64encode(binary).decode()),open('roads.json','w'),ensure_ascii=False,separators=(',',':'))
