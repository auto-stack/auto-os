'use strict';
// Interaction study only. The system controls and product content use fixtures.
const $ = s => document.querySelector(s);
const main = $('#screen'), grid = $('#grid'), overlay = $('#overlay');
const apps = {
  'file-manager':'文件管理器',notes:'备忘录',calendar:'日历',todo:'待办清单',browser:'浏览器',
  'auto-term':'终端','music-video-player':'音乐', 'book-reader':'阅读器', 'photo-gallery':'相册',
  'auto-edit':'编辑器', kanban:'看板', 'system-monitor':'系统监视器',clock:'时钟',
  'os-config':'系统设置',paint:'画板',calculator:'计算器',chat:'聊天',weather:'天气',
};
const music='music-video-player', files='file-manager';
const themes={thunder:'紫雷',tea:'茶舍',tide:'悬岩潮汐'};
const asset = (kind,name) => window.packed?.[kind+'/'+name] ||
  (kind==='wall' ? name==='tide' ? '../../../../assets/aunix/basalt-tide-wallpaper-v1.png' :
    '../../../../../auto-os-distro/branding/shared/backgrounds/aunix-'+name+'.png' :
    '../../../../assets/icons/'+kind+'/'+name+'.png');
const esc = v => String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const img = (app,sz=32) => `<img alt="" width="${sz}" height="${sz}" draggable="false" src="${asset(theme==='tea'?'light':'dark',app)}">`;
const btn = (action,label,html,cls='',extra='') => `<button type="button" class="${cls}" data-do="${action}" title="${esc(label)}" aria-label="${esc(label)}" ${extra}>${html??esc(label)}</button>`;
const ib = (a,t,i,size=18,cls='') => btn(a,t,icon(i,size),'ib '+cls);
const sw = on => `<i class="toggle ${on?'on':''}"></i>`;
const bar = (v) => `<span class="progress"><i style="width:${v}%"></i></span>`;
const time = s => Math.floor(s/60)+':'+String(s%60).padStart(2,'0');
const clamp=(n,a,b)=>Math.max(a,Math.min(b,n));
let W,H,cols,rows,dx,dy,zoom,uid=0,ws=0,editing=false,selected='',history=[],backup;
let theme='thunder', split=false, reduce=matchMedia('(prefers-reduced-motion: reduce)').matches;
let panel='',context='',savedFocus,noticeTimer,drag,ime='中',wifi=true,ssid='Studio 5G',bt=true,volume=54,light=86;
let note='周五评审\n\n• 检查浅色壁纸上的图标可读性\n• 演示工作区切换和通知中心\n• 整理新版桌面反馈';
const tracks=['风过山野','雨后的海岸','远方的灯塔'];
let playing=true, track=0, elapsed=93, downloading=true, download=62, island='music', pick=0;
let messages=[
  {id:'meeting',app:'calendar',when:'14:20',title:'桌面设计评审',body:'14:30 开始 · 设计会议室',unread:true,space:0},
  {id:'task',app:'todo',when:'14:05',title:'今天还有 2 项待办',body:'确认切换动效，归档交互稿',unread:true,space:0},
  {id:'read',app:'book-reader',when:'昨天',title:'阅读进度已同步',body:'《人间词话》 · 第 36 页',unread:false,space:1},
];
let dismissed=[],onlyUnread=false;
const todos=[['确认切换动效',false],['归档交互稿',false],['整理用户反馈',true]];
const spaces=[
  {name:'工作',pins:[files,'browser','notes','calendar','auto-term',music],wins:['notes',files],quiet:false,show:true},
  {name:'休闲',pins:[files,'photo-gallery',music,'book-reader','paint'],wins:['book-reader',music],quiet:true,show:true}
];
const current=()=>spaces[ws];
const wins=()=>current().wins;
const windows={};
for(const s of spaces)for(const id of s.wins) windows[id]={min:false};
const caption=id=>({notes:'周五评审', [files]:'设计资料', 'book-reader':'人间词话', [music]:tracks[track]}[id]||apps[id]);
const foreground=()=>current().show?'':wins().find(id=>!windows[id].min);
const kindNames={clock:'时间与天气',box:'应用橱窗',agenda:'日程',todo:'待办清单',player:'音乐',folder:'资料橱窗',read:'继续阅读',status:'系统监视'};
const limits={clock:[3,2],box:[2,2],agenda:[4,2],todo:[3,2],player:[3,2],folder:[3,2],read:[3,2],status:[2,2],app:[1,1]};
function item(kind,x,y,w,h,data){
  return {id:'g'+ ++uid,kind,x,y,w,h,data};
}
function seed(i) {
  const left=i?['paint','photo-gallery','book-reader','weather',music,'browser']:['auto-edit','auto-term','kanban','notes','calculator','system-monitor'];
  const shortcuts=i?['clock',files]:[files,'browser','os-config'];
  return [
    item('clock',0,0,3,2),
    item('box',0,2,3,3,{name:i?'兴趣收藏':'常用工具',apps:left}),
    ...shortcuts.map((app,n)=>item('app',n,5,1,1,app)),
    ...(i?[item('player',cols-4,1,4,2),item('read',cols-4,3,4,2)]:
      [item('agenda',cols-4,1,4,2),item('todo',cols-4,3,4,2)]),
  ];
}
const layout=()=>current().items;
// A new wallpaper inherits shortcuts, but can keep its own card positions.
function changeTheme(next){
  if(theme===next)return;
  for(const s of spaces){
    s.byTheme??={};
    s.byTheme[theme]=s.items.map(({id,x,y,right})=>({id,x,y,right}));
    s.items=s.items.map(t=>{
      const old=s.byTheme[next]?.find(o=>o.id===t.id);
      if(old)return {...t,...old};
      return t.right===undefined?t:{...t,right:next==='tea'?Math.ceil(cols*.19):0};
    });
    fitList(s.items);
  }
  theme=next;
}
const rect=t=>`left:${dx+t.x*88}px;top:${dy+t.y*80}px;width:${t.w*88-8}px;height:${t.h*80-8}px`;
function fits(t,list=layout()){
  return t.x>=0&&t.y>=0&&t.x+t.w<=cols&&t.y+t.h<=rows&&
    !list.some(o=>o.id!==t.id&&!o.parked&&o.x<t.x+t.w&&t.x<o.x+o.w&&o.y<t.y+t.h&&t.y<o.y+o.h);
}
function vacant(t,list=layout()){
  const cells=[];
  for(let y=0;y<=rows-t.h;y++)for(let x=0;x<=cols-t.w;x++)cells.push({...t,x,y});
  const d=a=>Math.abs(t.y-a.y)+Math.abs(t.x-a.x);
  return cells.sort((a,b)=>d(a)-d(b)).find(o=>fits(o,list));
}
function fitList(list){
  const visible=[];
  for(const t of list){
    const wanted={...t,x:t.right===undefined?t.x:cols-t.w-t.right,parked:false};
    const actual=fits(wanted,visible)?wanted:vacant(wanted,visible);
    if(actual){Object.assign(t,actual); visible.push(t)}else t.parked=true;
  }
}
function size(){
  zoom=Math.min(1,innerWidth/1100,innerHeight/680);
  W=innerWidth/zoom; H=innerHeight/zoom;
  main.style.cssText=`width:${W}px;height:${H}px;transform:scale(${zoom});--light:${.48+light*.006}`;
  // Reserve the island/title bar and dock in both variants, including while editing.
  cols=Math.floor((W-40)/88);rows=Math.floor((H-144)/80);
  dx=Math.round((W-cols*88+8)/2);dy=64+Math.round((H-144-rows*80)/2);
  for(const [i,s] of spaces.entries()){
    if(!s.items){
      s.items=seed(i);
      s.items.filter(t=>t.x===cols-4).forEach(t=>{t.right=0;if(rows<8)t.y--});
    }
    fitList(s.items);
  }
  paint();
}
function shortcuts(list,cls='shortcut'){
  return list.map(id=>btn('app:'+id,apps[id],img(id,cls==='launcherApp'?48:40)+`<span>${apps[id]}</span>`,cls)).join('');
}
function tasks(){
  return todos.map(([name,done],i)=>btn('task:'+i,(done?'恢复':'完成')+name,
    `<i>${done?icon('check',12):''}</i><span>${name}</span>`,'task '+(done?'done':''),'aria-pressed="'+done+'"')).join('');
}
const cover=()=>`<div class="cover" style="background-image:url('${asset('wall',['tide','tea','thunder'][track])}')"></div>`;
function controls(){
  return `<div class="transport">${ib('track:-1','上一首','prev',17)}${ib('play',playing?'暂停':'播放',playing?'pause':'play',20,'primary')}${ib('track:1','下一首','next',17)}</div>`;
}
function player(){
  return `<div class="player row">${cover()}<div class="grow"><b>${tracks[track]}</b><small>山川集 · 纯音乐</small></div>${controls()}</div>
    <div class="row seek"><small class="elapsed">${time(elapsed)}</small><input type="range" aria-label="播放位置" data-slider="seek" value="${elapsed}" max="247"><small>4:07</small></div>`;
}
function agenda(){
  return `<div class="row"><strong>12 月</strong><div class="grow"></div>${ib('app:calendar','打开日历','calendar',17)}</div>
    <div class="week">${[...'一二三四五六日'].map((d,i)=>`<span>${d}<b class="${i===4?'today':''}">${21+i}</b></span>`).join('')}</div>
    ${btn('app:calendar','查看桌面设计评审','<i></i><b>14:30</b>桌面设计评审'+icon('right',15),'event')}`;
}
function contents(t){
  switch(t.kind){
    case 'clock':return btn('app:clock','打开时钟',`<span class="digits">14:28</span><span class="date">12月25日　周五 <em></em> ${icon('sun',17)} 16°</span>`,'clockface');
    case 'box':return `<div class="row"><strong>${esc(t.data.name)}</strong>${ib('box:'+t.id,'管理橱窗','more')}</div><div class="icons" style="--nx:${t.w}">${shortcuts(t.data.apps)}</div>`;
    case 'app':return btn('app:'+t.data,apps[t.data],img(t.data,48)+`<span>${apps[t.data]}</span>`,'shortcut');
    case 'agenda':return agenda();
    case 'todo':return `<div class="row"><strong>今日待办</strong><small>${todos.filter(t=>t[1]).length} / ${todos.length}</small><div class="grow"></div>${ib('app:todo','打开待办清单','right',16)}</div>${tasks()}`;
    case 'player':return player();
    case 'read':return btn('app:book-reader','继续阅读','<span class="book">人间词话</span><div class="grow"><small>继续阅读</small><h3>人间词话</h3>第 36 页　·　42%'+bar(42)+'</div>','reading');
    case 'status':return `<strong>系统监视</strong><p>CPU　18%</p>${bar(18)}<p>内存　54%</p>${bar(54)}`;
    case 'folder':return `<div class="row"><strong>设计资料</strong>${ib('app:'+files,'查看示例目录','folder')}</div>${fileRows()}`;
  }
}
const tileName=t=>t.kind==='app'?apps[t.data]:t.kind==='box'?t.data.name:kindNames[t.kind];
function drawGrid(){
  main.classList.toggle('editing',editing);
  grid.innerHTML=(editing?`<div class="guides" style="left:${dx-4}px;top:${dy-4}px;width:${cols*88}px;height:${rows*80}px"></div>`:'')+
    layout().filter(t=>!t.parked).map(t=>`<article class="tile ${t.kind} ${editing&&selected===t.id?'chosen':''}" data-id="${t.id}" style="${rect(t)}"
      ${editing?'tabindex="0" aria-label="'+esc(tileName(t))+' '+t.w+'×'+t.h+'"':''}>
      <div class="inside" ${editing?'inert':''}>${contents(t)}</div>${editing?`<label>${t.w}×${t.h}</label>${t.kind!=='app'?'<i class="resize">'+icon('resize',21)+'</i>':''}`:''}</article>`).join('');
  const target=layout().find(t=>t.id===selected);
  $('#editbar').innerHTML=editing?`<div class="sheet edittools row"><strong>整理桌面</strong>
    ${btn('panel:add','添加',icon('plus')+'添加','sub')}${ib('undo','撤销','undo')}
    ${target?btn('remove','移除所选','移除','sub'):''}${target?.kind==='box'?btn('box:'+target.id,'编辑橱窗','编辑橱窗','sub'):''}
    <small>${target?esc(tileName(target))+' · '+target.w+'×'+target.h:'拖动排列，空白处框选新橱窗'}</small><div class="grow"></div>
    ${btn('cancel','取消',null,'sub')}${btn('done','完成',null,'primary')}</div>`:'';
}
function drawIsland(){
  const wave=`<span class="wave ${playing?'pulse':''}">${[6,15,10,18,8].map((n,i)=>`<i style="height:${n}px;animation-delay:-${i*.21}s"></i>`).join('')}</span>`;
  $('#activity').innerHTML=`<div class="capsule">${island==='music'?
    btn('panel:island','打开活动岛',cover()+'<b>'+tracks[track]+'</b>'+wave,'song')+ib('play',playing?'暂停':'播放',playing?'pause':'play',16):
    btn('panel:island','查看下载',icon('download')+' Aunix　'+download+'%','song')+ib('transfer',downloading?'暂停下载':'继续下载',downloading?'pause':'play',16)}</div>`;
}
function drawBar(){
  const count=messages.filter(m=>m.unread).length;
  const dock=[...new Set([...current().pins,...wins()])];
  $('#bar').innerHTML=`<div class="left row">
    ${btn('panel:launch','启动器',`<svg width="32" height="30" viewBox="19000 13000 42000 36500" fill="currentColor"><path d="M44606 48215H35072L39568 39196ZM33048 25748L39563 14208 59466 48216H49733L41551 33570C39533 29957 36913 27117 33048 25748ZM20365 48215L30894 29562Q34800 31260 36933 34479L30086 48215Z"/></svg>`,'logo')}
    <em></em>${spaces.map((s,i)=>btn('space:'+i,s.name,icon(i?'rest':'work',16)+s.name,i===ws?'desk active':'desk','aria-pressed="'+(i===ws)+'"')).join('')}
    ${ib('panel:overview','工作区总览与移窗','overview',18)}</div>
    <div class="dock row">${dock.map(id=>btn('dock:'+id,apps[id],img(id,38),`dockitem ${wins().includes(id)?'running':''} ${foreground()===id?'front':''}`)).join('')}<em></em>${ib('panel:switcher','切换应用 · Ctrl + 反引号','switch',22)}</div>
    <div class="right row">${ib('edit','整理桌面','edit',17)}${ib('panel:style','外观与桌面变体',theme==='tea'?'sun':'moon')}
    <em></em>${btn('panel:ime','输入法 · '+ime,ime,'ime')}
    ${btn('panel:control','控制中心',icon(wifi&&ssid?'wifi':'offline',19)+icon(volume?'volume':'mute',18)+icon('battery',21),'signals')}
    ${btn('panel:notes','通知中心',icon('bell',19)+(count?' <sup>'+count+'</sup>':''),'bell')}
    ${btn('app:calendar','日历','14:28','now')}${btn('show','显示或恢复桌面','','sliver')}</div>`;
  $('#bar').querySelectorAll('[data-do="panel:'+panel+'"]').forEach(b=>b.classList.add('active'));
}
function paint(){
  main.dataset.theme=theme;
  main.classList.toggle('split',split);
  main.classList.toggle('reduce',reduce);
  $('#wall').style.backgroundImage=`url("${asset('wall',theme)}")`;
  drawGrid();drawWindows();drawIsland();drawBar();
}

function fileRows(){
  return ['交互评审','界面素材','归档'].map(n=>btn('folder:'+n,n,icon('folder',17)+n+icon('right',14),'line')).join('');
}
function winBody(id){
  if(id==='notes')return `<textarea aria-label="备忘录草稿" spellcheck="false">${esc(note)}</textarea>`;
  if(id===files)return '<small>主目录　/　设计资料</small><h2>设计资料</h2>'+fileRows();
  if(id==='todo')return '<h2>今天</h2>'+tasks();
  if(id==='calendar')return agenda()+'<p>14:30 – 15:15　设计会议室</p><p>16:00 – 16:30　整理评审记录</p>';
  if(id===music)return player();
  if(id==='book-reader')return '<div class="prose"><small>卷上　·　第三十六页</small><h2>人间词话</h2>词以境界为最上。有境界则自成高格，自有名句。五代北宋之词所以独绝者在此。</div>';
  if(id==='clock')return '<div class="bigtime">14:28</div><p>2026 年 12 月 25 日　星期五</p>';
  if(id==='system-monitor')return contents({kind:'status'});
  return `<div class="empty">${img(id,64)}<h2>${apps[id]}</h2><small>示例窗口 · 拖动标题栏，或移至${spaces[1-ws].name}桌面</small></div>`;
}
let caret=[0,0],noteScroll=0;
function focusDraft(){
  const field=$('.focused textarea');
  if(!field||panel)return;
  field.focus({preventScroll:true});
  field.setSelectionRange(...caret);
  field.scrollTop=noteScroll;
}
function drawWindows(){
  const before=$('.window textarea');
  const focused=before&&before===document.activeElement;
  if(before){
    caret=[before.selectionStart,before.selectionEnd,before.selectionDirection];
    noteScroll=before.scrollTop;
  }
  $('#windows').innerHTML=current().show||editing?'':wins().filter(id=>!windows[id].min).reverse().map((id,i)=>{
    const v=windows[id], pos=Object.keys(windows).indexOf(id)%4;
    v.x=clamp(v.x??W*.28+pos*46,10,W-510);
    v.y=clamp(v.y??H*.19+pos*48,62,H-436);
    const style=v.full?'inset:62px 4px 80px;width:auto;height:auto':`left:${v.x}px;top:${v.y}px`;
    return `<article class="window sheet ${id===foreground()?'focused':''}" style="${style}" data-win="${id}">
      <header class="row">${img(id,23)}<b>${apps[id]}</b><div class="grow"></div>
      ${btn('move:'+id,'移至'+spaces[1-ws].name,icon('move',15)+'移至'+spaces[1-ws].name,'send')}
      ${ib('min:'+id,'最小化','minus',16)}${ib('max:'+id,'最大化或还原','max',16)}${ib('close:'+id,'关闭','close',16)}</header>
      <div class="winbody">${winBody(id)}</div></article>`;
  }).join('');
  const after=$('.window textarea');
  if(after){after.setSelectionRange(...caret);after.scrollTop=noteScroll}
  if(focused)focusDraft();
}
function head(title,back){
  return `<div class="row heading">${back?ib('panel:'+back,'返回','left'):''}<h2 class="grow">${title}</h2>${ib('dismiss','关闭面板','close')}</div>`;
}
function line(a,ic,title,details='',end=icon('right',15),cls=''){
  return btn(a,title,icon(ic,19)+`<div class="grow">${title}${details?'<small>'+details+'</small>':''}</div>`+end,'line '+cls);
}
function switches(){
  return btn('quiet','免打扰',icon('moon')+`<span class="grow">${current().name} · 免打扰</span>${sw(current().quiet)}`,'line');
}
function settings(){
  return head('控制中心')+`<div class="row caption"><small>Aunix　·　模拟设备</small><span class="grow"></span>${icon('battery')} 82%</div>
    <div class="pair">${line('panel:net',wifi?'wifi':'offline','无线网络',wifi?(ssid||'未连接'):'已关闭',icon('right',15),wifi?'active':'')}
    ${line('bt','bluetooth','蓝牙',bt?'已开启':'已关闭',sw(bt),bt?'active':'')}</div>
    ${switches()}${[['light','sun','亮度',light],['volume',volume?'volume':'mute','音量',volume]].map(([id,g,label,n])=>`<label class="row slider">${icon(g)}${label}<input type="range" data-slider="${id}" value="${n}" min="0" max="100"><small>${n}%</small></label>`).join('')}
    <hr>${line('panel:ime','apps','输入法',ime==='中'?'简体中文 · 拼音':'English (US)')}
    <div class="row foot">${btn('panel:style','桌面外观',icon('gear')+'桌面外观','sub')}<div class="grow"></div>${ib('panel:help','原型操作说明','help')}${ib('panel:lock','锁屏预览','lock')}${ib('panel:power','电源菜单','power')}</div>`;
}
function noticeCenter(){
  const list=messages.filter(n=>!onlyUnread||n.unread);
  return head('通知中心')+switches()+`<div class="row tabs">${btn('filter:all','全部',null,!onlyUnread?'active':'')}${btn('filter:unread','未读',null,onlyUnread?'active':'')}<div class="grow"></div>${btn('seen','全部已读',null,'link')}</div>
    ${!onlyUnread?`<div class="section">正在进行</div><div class="notice"><div class="row">${icon('download')}<b class="grow">Aunix 预览镜像</b><small>${downloading?'下载中':'已暂停'} · ${download}%</small>${ib('transfer',downloading?'暂停下载':'继续下载',downloading?'pause':'play',15)}</div>${bar(download)}</div>`:''}
    <div class="section">${onlyUnread?'未读':'最近'} · ${list.length}</div>
    ${list.map(n=>`<div class="notice"><div class="row">${img(n.app,22)}<b>${apps[n.app]}</b>${n.unread?'<i class="dot"></i>':''}<div class="grow"></div><small>${spaces[n.space].name} · ${n.when}</small>${ib('drop:'+n.id,'清除这条通知','close',15)}</div>
      ${btn('message:'+n.id,'打开'+n.title,`<b>${n.title}</b><small>${n.body}</small>`,'message')}</div>`).join('')||'<p class="empty">没有更多通知</p>'}
    <div class="row foot">${dismissed.length?btn('restore','撤销清除',icon('undo')+'撤销清除','sub'):''}<div class="grow"></div>${list.length?btn('clear','清除当前列表',null,'sub'):''}</div>`;
}
function appearance(){
  return head('外观与布局')+`<div class="section">桌面主题</div><div class="row samples">${Object.entries(themes).map(([id,name])=>btn('theme:'+id,name,
    `<img alt="" src="${asset('wall',id)}">${name}`,theme===id?'active':'')).join('')}</div>
    <div class="section">桌面变体 · Auto 设计预览</div>
    ${line('variant:bottom','minus','经典底栏','工作区、应用与状态在底部',split?'':icon('check'))}
    ${line('variant:split','overview','分离式','顶部状态栏与悬浮程序坞',split?icon('check'):'')}
    <hr>${line('reduce','eye','减少动态效果','',sw(reduce))}${line('edit','edit','整理桌面','添加小组件或创建橱窗')}
    ${line('panel:help','help','原型操作说明')}`;
}
function islandPanel(){
  return `<div class="row tabs">${btn('island:music','音乐',null,island==='music'?'active':'')}${btn('island:download','下载',null,island==='download'?'active':'')}<div class="grow"></div>${ib('dismiss','收起活动岛','close')}</div>
    ${island==='music'?player():`<div class="row"><b class="grow">Aunix 预览镜像</b>${download}%　${ib('transfer',downloading?'暂停下载':'继续下载',downloading?'pause':'play')}</div>${bar(download)}<p>${downloading?'下载中':'已暂停'} · 2.48 / 4.00 GB</p>`}
    <div class="row foot">${island==='music'?btn('add:player','同时放到桌面',icon('pin',15)+'放到桌面','sub')+btn('app:'+music,'打开播放器',null,'sub'):btn('panel:notes','前往通知中心',null,'sub')}</div>`;
}
function miniature(s){
  const icons={agenda:'calendar',todo:'todo',player:music,folder:files,read:'book-reader',status:'system-monitor'};
  const tiles=s.items.filter(t=>!t.parked).map(t=>{
    let body='';
    if(t.kind==='clock')body='14:28';
    else if(t.kind==='box')body=t.data.apps.slice(0,6).map(id=>img(id,12)).join('');
    else if(t.kind==='app')body=img(t.data,13);
    else body=img(icons[t.kind],14)+tileName(t);
    return `<i class="mini-${t.kind}" style="left:${100*t.x/cols}%;top:${100*t.y/rows}%;width:${95*t.w/cols}%;height:${90*t.h/rows}%">${body}</i>`;
  }).join('');
  if(s.show)return tiles;
  return tiles+s.wins.filter(id=>!windows[id].min).slice(0,3).reverse().map((id,i)=>
    `<span class="miniwin" style="left:${26+5*i}%;top:${10+8*i}%">${img(id,22)}${esc(caption(id))}</span>`).join('');
}
function overview(){
  return head('工作区总览')+`<div class="pair">${spaces.map((s,i)=>`<section class="workspace ${i===ws?'here':''}">
    ${btn('space:'+i,s.name,`<span class="row">${icon(i?'rest':'work')}<b>${s.name}</b>${i===ws?'· 当前':''}<span class="grow"></span>${s.quiet?'免打扰':''}</span>
      <span class="mini" style="background-image:url('${asset('wall',theme)}')">${miniature(s)}</span>`,'spaceview')}
    ${s.wins.map(id=>`<div class="row">${btn('app:'+id,apps[id],img(id,25)+esc(caption(id)),'grow')}${btn('move:'+id,'移至'+spaces[1-i].name,icon('move',14)+'移至'+spaces[1-i].name,'sub')}</div>`).join('')||'<p>尚未打开窗口</p>'}</section>`).join('')}</div>`;
}
function preview(id){
  if(id==='notes')return esc(note).replaceAll('\n','<br>');
  if(id===files)return ['交互评审','界面素材','归档'].map(n=>`<p>${icon('folder',15)}　${n}</p>`).join('');
  if(id===music)return cover()+tracks[track];
  if(id==='todo')return todos.map(([name,done])=>`<p>${done?'✓':'○'}　${name}</p>`).join('');
  return img(id,58);
}
function addPanel(){
  const parked=layout().filter(t=>t.parked);
  return head('添加到桌面')+`<div class="pair">${[['box','4×4'],['wide','8×3'],['folder','4×2'],['player','4×2'],['agenda','4×2'],['todo','3×2'],['clock','3×2'],['status','2×2']].map(([kind,span])=>btn('add:'+kind,(kind==='wide'?'宽橱窗':kindNames[kind]),`<div>${kind==='wide'?'宽橱窗':kindNames[kind]}<small>${span}</small></div>${icon('plus',16)}`,'sub')).join('')}</div>
    <div class="section">快捷方式 · 1×1</div><div class="appgrid">${Object.keys(apps).map(id=>btn('add:app:'+id,apps[id],img(id,34)+apps[id],'shortcut')).join('')}</div>
    ${parked.length?'<div class="section">暂存 · 空间足够时自动放回</div>'+parked.map(t=>esc(tileName(t))).join('、'):''}`;
}
function content(){
  switch(panel){
    case 'control':return settings();
    case 'island':return islandPanel();
    case 'style':return appearance();
    case 'notes':return noticeCenter();
    case 'overview':return overview();
    case 'add':return addPanel();
    case 'menu':return line('edit','edit','整理桌面')+line('panel:style','sun','外观与布局')+line('panel:overview','overview','工作区总览')+line('panel:help','help','原型操作说明');
    case 'ime':return head('输入法')+`<small>模拟设备　·　Fcitx 5</small>${line('ime:中','apps','简体中文','拼音',ime==='中'?icon('check'):'')}${line('ime:EN','apps','English (US)','美国键盘',ime==='EN'?icon('check'):'')}`;
    case 'net':return head('无线网络','control')+line('wifi',wifi?'wifi':'offline','Wi-Fi','',sw(wifi))+(wifi?
      '<div class="section">模拟网络</div>'+['Studio 5G','Aunix Guest','Lab'].map(n=>line('join:'+n,'wifi',n,n===ssid?'已连接':n==='Lab'?'需要授权':'已保存',n===ssid?icon('check'):icon('right',15))).join(''):'<p>无线网络已关闭</p>');
    case 'power':return head('电源','control')+line('panel:lock','lock','锁屏预览')+['休眠','重启','关机'].map(n=>line('confirm:'+n,'power',n)).join('');
    case 'confirm':return head(context+'？','power')+'<p>请先保存未完成的工作。原型仅演示确认步骤。</p><div class="row">'+btn('dismiss','取消',null,'sub')+btn('simulate',context+'演示',null,'primary')+'</div>';
    case 'lock':return '<div class="bigtime">14:28</div><p>12月25日　周五</p><p>锁屏预览 · 通知内容已隐藏</p>'+btn('dismiss','返回演示桌面',null,'primary');
    case 'box':{
      const t=layout().find(t=>t.id===context);
      return head('编辑橱窗')+`<input aria-label="橱窗名称" id="boxname" maxlength="18" value="${esc(t.data.name)}"><p>点选要保留的快捷方式。移除入口会保留应用。</p><div class="appgrid">${Object.keys(apps).map(id=>btn('member:'+id,apps[id],img(id,36)+apps[id],'shortcut '+(t.data.apps.includes(id)?'active':''))).join('')}</div><div class="row foot">${btn('dismiss','完成',null,'primary')}</div>`;
    }
    case 'launch':return `<div class="row search">${icon('search',20)}<input id="query" aria-label="搜索应用" placeholder="搜索应用或系统设置"></div><div class="section">所有应用</div><div class="appgrid">${shortcuts(Object.keys(apps),'launcherApp')}</div><hr><div class="row">${btn('panel:help','原型操作说明',icon('help')+'操作说明','sub')}<div class="grow"></div>${ib('panel:style','外观','gear')}${ib('panel:power','电源','power')}</div>`;
    case 'switcher':return `<div class="row"><strong>${current().name} · 最近窗口</strong><div class="grow"></div>${btn('panel:overview','所有工作区',null,'sub')}</div>
      <div class="previews">${wins().map((id,i)=>btn('app:'+id,apps[id],`<span class="row">${img(id,22)}${esc(caption(id))}</span><span class="preview">${preview(id)}</span>`,pick===i?'active':'')).join('')||'<p>当前工作区没有窗口</p>'}</div><small>← → 选择　 Enter 切换　 Esc 返回</small>`;
    case 'help':return head('桌面交互原型')+`<p>使用演示数据，刷新重置。所有系统操作、媒体和下载均为模拟。按 ? 可再次查看。</p>
      <p><b>右键桌面或点笔形按钮</b>　进入整理模式，拖动组件或右下角调整大小。在空白处框选至少 2×2 格创建橱窗。选中后方向键移动，Shift 加方向键缩放，Ctrl + Z 撤销。</p>
      <p><b>Ctrl + ← / →</b>　切换工作或休闲。点总览可移窗，点底栏右边缘临时显示桌面。</p>
      <p><b>Ctrl + 反引号</b>　调出最近窗口。点顶部活动岛可控制播放和下载，点右侧月亮或太阳更换桌面变体。</p>${btn('dismiss','开始体验',null,'primary')}`;
  }
}

function toast(msg){
  const out=$('#toast');out.textContent=msg;out.classList.add('open');
  clearTimeout(noticeTimer);noticeTimer=setTimeout(()=>out.classList.remove('open'),2600);
}
function openPanel(p,c=''){
  if(!panel)savedFocus=document.activeElement;
  panel=p;context=c;overlay.hidden=false;
  if(p==='switcher')pick=Math.min(1,wins().length-1);
  refresh();
}
function refresh(){
  if(!panel)return;
  const prev=overlay.contains(document.activeElement)?document.activeElement.dataset.do:'';
  const sc=overlay.firstChild?.scrollTop||0;
  overlay.className=panel;
  overlay.innerHTML=`<section class="sheet popup" role="dialog" aria-modal="true" aria-label="${esc(panel)}">${content()}</section>`;
  const popup=overlay.firstChild;
  (popup.querySelector('input[type="text"],#query,#boxname')&& !prev ? popup.querySelector('input[type="text"],#query,#boxname') :
    [...popup.querySelectorAll('button')].find(el=>el.dataset.do===prev)||popup.querySelector('button'))?.focus({preventScroll:true});
  if(prev)popup.scrollTop=sc;
  popup.querySelector('.previews .active')?.scrollIntoView({block:'nearest',inline:'nearest'});
  drawBar();
}
function dismiss(){
  if(!panel)return;
  panel='';overlay.hidden=true;overlay.innerHTML='';
  drawBar();
  if(savedFocus?.isConnected)savedFocus.focus({preventScroll:true});
  else if(savedFocus?.dataset.do)[...main.querySelectorAll('button')].find(b=>b.dataset.do===savedFocus.dataset.do)?.focus({preventScroll:true});
  else focusDraft();
}
function space(i){
  dismiss();if(ws===i)return;
  const d=i-ws;ws=i;paint();focusDraft();
  if(!reduce)$('#space').animate([{opacity:.35,transform:`translateX(${d*65}px)`},{opacity:1,transform:'none'}],{duration:210,easing:'cubic-bezier(.2,.8,.2,1)'});
}
function activate(id,dock=false){
  dismiss();
  if(id==='os-config')return openPanel('style');
  const minimize=dock&&foreground()===id;
  const owner=spaces.findIndex(s=>s.wins.includes(id));
  if(owner>=0&&ws!==owner){space(owner);toast('已回到'+current().name+'桌面')}
  if(minimize){windows[id].min=true}
  else{
    windows[id]??={};
    windows[id].min=false;
    current().wins=[id,...wins().filter(n=>n!==id)];current().show=false;
  }
  drawWindows();drawBar();focusDraft();
  if(!reduce&&foreground()===id)$('#windows .focused').animate([{opacity:.6,transform:'scale(.98)'},{opacity:1,transform:'none'}],{duration:115});
}
function startEdit(){
  if(editing)return;
  dismiss();backup=structuredClone(layout());history=[];selected='';editing=true;paint();
}
function saveStep(){history.push(structuredClone(layout()))}
function undo(){
  if(!history.length)return toast('没有可撤销的操作');
  current().items=history.pop();fitList(layout());selected='';drawGrid();
}
function finish(cancel){
  dismiss();
  if(cancel){current().items=backup;fitList(layout())}
  editing=false;selected='';history=[];paint();
}
function selectTile(id){
  selected=id;drawGrid();grid.querySelector('.chosen')?.focus({preventScroll:true});
}
function addTile(kind,id){
  const wide=kind==='wide';
  if(wide)kind='box';
  let [w,h]=limits[kind];
  if(kind==='box'){w=wide?8:4;h=wide?3:4}
  if(['folder','player'].includes(kind))w=4;
  const t=vacant(item(kind,Math.floor(cols/2-w/2),1,w,h,kind==='box'?{name:'新橱窗',apps:['notes','calendar','todo']}:id));
  if(!t)return toast('没有足够的连续空格，请先移动其他项目');
  dismiss();if(editing)saveStep();
  layout().push(t);if(editing)selectTile(t.id);else{drawGrid();toast('已放到'+current().name+'桌面')}
}
function changeTile(t){
  if(!fits(t))return toast('位置已占用或超出桌面，保留原位');
  saveStep();delete t.right;
  const index=layout().findIndex(o=>o.id===t.id);
  if(index===-1)layout().push(t);else layout()[index]=t;
  selectTile(t.id);
}
function act(action){
  const [a,b,c]=action.split(':');
  const tile=()=>layout().find(t=>t.id===context);
  switch(a){
    case 'panel':return openPanel(b);
    case 'dismiss':return dismiss();
    case 'space':return space(+b);
    case 'app':case 'dock':return activate(b,a==='dock');
    case 'show':current().show=!current().show;break;
    case 'close':current().wins=wins().filter(id=>id!==b);delete windows[b];break;
    case 'min':windows[b].min=true;break;
    case 'max':windows[b].full=!windows[b].full;break;
    case 'move':{
      const idx=spaces.findIndex(s=>s.wins.includes(b));
      const target=spaces[1-idx];
      spaces[idx].wins=spaces[idx].wins.filter(id=>id!==b);
      target.wins.unshift(b);windows[b].min=false;target.show=false;
      toast('已将'+apps[b]+'移至'+target.name+'桌面');break;
    }
    case 'edit':return startEdit();
    case 'done':return finish(false);
    case 'cancel':return finish(true);
    case 'remove':saveStep();current().items=layout().filter(t=>t.id!==selected);selected='';fitList(layout());break;
    case 'undo':return undo();
    case 'add':return addTile(b,c);
    case 'box':if(editing)saveStep();return openPanel('box',b);
    case 'member':{
      const list=tile().data.apps;
      if(list.includes(b))list.splice(list.indexOf(b),1);else list.push(b);break;
    }
    case 'task':{
      todos[b][1]=!todos[b][1];
      const n=messages.find(m=>m.id==='task');
      if(n){n.title='今天还有 '+todos.filter(t=>!t[1]).length+' 项待办';n.body=todos.filter(t=>!t[1]).map(t=>t[0]).join('，')||'全部完成'}break;
    }
    case 'folder':return toast('示例目录 · '+b+'　未连接本机文件');
    case 'play':playing=!playing;break;
    case 'transfer':downloading=!downloading;break;
    case 'track':track=(track+tracks.length+(+b))%tracks.length;elapsed=0;playing=true;break;
    case 'island':island=b;break;
    case 'theme':changeTheme(b);break;
    case 'variant':split=b==='split';size();break;
    case 'reduce':reduce=!reduce;break;
    case 'bt':bt=!bt;break;
    case 'wifi':wifi=!wifi;break;
    case 'join':if(b==='Lab')return toast('未获连接授权，已保留原网络');ssid=b;break;
    case 'ime':ime=b;dismiss();break;
    case 'quiet':current().quiet=!current().quiet;break;
    case 'filter':onlyUnread=b==='unread';break;
    case 'seen':messages.forEach(m=>m.unread=false);break;
    case 'message':{
      const n=messages.find(m=>m.id===b);n.unread=false;
      const target=spaces.findIndex(s=>s.wins.includes(n.app));
      space(target===-1?n.space:target);return activate(n.app);
    }
    case 'clear':case 'drop':
      dismissed=messages.filter(m=>b?m.id===b:!onlyUnread||m.unread);
      messages=messages.filter(m=>!dismissed.includes(m));break;
    case 'restore':messages=[...dismissed,...messages];dismissed=[];break;
    case 'confirm':return openPanel('confirm',b);
    case 'simulate':dismiss();return toast('演示结束，未执行系统操作');
  }
  paint();refresh();
}
main.addEventListener('click',e=>{
  if(e.target===overlay){if(panel!=='lock')dismiss();return}
  const b=e.target.closest('button[data-do]');
  if(b)act(b.dataset.do);
});
main.addEventListener('contextmenu',e=>{
  e.preventDefault();if(!editing&&!panel&&!e.target.closest('.window'))openPanel('menu');
});
main.addEventListener('input',({target:t})=>{
  if(t.matches('textarea'))note=t.value;
  if(t.id==='boxname'){layout().find(o=>o.id===context).data.name=t.value.trim()||'新橱窗';drawGrid()}
  if(t.id==='query'){
    overlay.querySelectorAll('.launcherApp').forEach(el=>{
      el.hidden=!(el.textContent+el.dataset.do.slice(4)).toLowerCase().includes(t.value.trim().toLowerCase());
    });
    overlay.querySelector('.section').textContent=overlay.querySelector('.launcherApp:not([hidden])')?'所有应用':'没有匹配的应用';
  }
  const slider=t.dataset.slider;
  if(slider==='seek'){elapsed=+t.value;syncPlayback()}
  if(slider==='light'||slider==='volume'){
    if(slider==='light'){light=+t.value;main.style.setProperty('--light',.48+light*.006)}
    else{volume=+t.value;drawBar()}
    t.nextElementSibling.textContent=t.value+'%';
  }
});
function syncPlayback(){
  document.querySelectorAll('.elapsed').forEach(el=>el.textContent=time(elapsed));
  document.querySelectorAll('[data-slider="seek"]').forEach(el=>el.value=elapsed);
}
setInterval(()=>{
  if(!playing)return;
  if(++elapsed>247){
    elapsed=0;track=(track+1)%tracks.length;drawIsland();
    if(panel==='island')refresh();
    document.querySelectorAll('.player.row').forEach(el=>{
      el.querySelector('b').textContent=tracks[track];
      el.querySelector('.cover').outerHTML=cover();
    });
  }
  syncPlayback();
},1000);

const cell=e=>({x:Math.floor((e.clientX/zoom-dx+4)/88),y:Math.floor((e.clientY/zoom-dy+4)/80)});
main.addEventListener('pointerdown',e=>{
  if(panel||e.button!==0)return;
  const win=e.target.closest('.window');
  if(win){
    const id=win.dataset.win, v=windows[id];
    if(foreground()!==id){
      current().wins=[id,...wins().filter(n=>n!==id)];
      for(const w of document.querySelectorAll('.window')){
        w.style.zIndex=wins().length-wins().indexOf(w.dataset.win);
        w.classList.toggle('focused',w===win);
      }
      drawBar();
    }
    if(e.target.closest('header')&&!e.target.closest('button')&&!v.full)
      drag={win,v,x:e.clientX/zoom-v.x,y:e.clientY/zoom-v.y};
    return;
  }
  if(!editing||!grid.contains(e.target))return;
  const target=e.target.closest('.tile');
  const t=layout().find(t=>t.id===target?.dataset.id);
  const at=cell(e);
  drag={at,t,resize:!!e.target.closest('.resize'),cx:e.clientX,cy:e.clientY};
  if(t)selectTile(t.id);
});
window.addEventListener('pointermove',e=>{
  if(!drag)return;
  const {win,v,x,y,t,at,resize,cx,cy}=drag;
  if(win){
    v.x=clamp(e.clientX/zoom-x,10,W-510);v.y=clamp(e.clientY/zoom-y,62,H-436);
    win.style.left=v.x+'px';win.style.top=v.y+'px';return;
  }
  if(Math.hypot(e.clientX-cx,e.clientY-cy)<6*zoom&&!drag.ghost)return;
  const p=cell(e),mx=p.x-at.x,my=p.y-at.y;
  if(!drag.ghost){
    drag.ghost=document.createElement('div');grid.append(drag.ghost);
  }
  const proposed=t?{...t}:item('box',Math.min(at.x,p.x),Math.min(at.y,p.y),1+Math.abs(mx),1+Math.abs(my),{name:'新橱窗',apps:[]});
  if(t){
    if(resize){proposed.w+=mx;proposed.h+=my}
    else{proposed.x+=mx;proposed.y+=my}
  }
  const [mw,mh]=limits[proposed.kind];
  drag.valid=proposed.w>=mw&&proposed.h>=mh&&fits(proposed);
  drag.next=proposed;
  drag.ghost.style.cssText=rect(proposed);
  drag.ghost.className='ghost '+(drag.valid?'':'bad');
  drag.ghost.textContent=drag.valid?proposed.w+'×'+proposed.h:'不可放置';
});
function release(cancel){
  const d=drag;drag=null;
  if(!d||d.win)return;
  d.ghost?.remove();if(cancel)return;
  if(!d.next){if(!d.t)selectTile('');return}
  if(!d.valid)return toast('请选空白区域，橱窗最小为 2×2');
  changeTile(d.next);
  if(!d.t)openPanel('box',d.next.id);
}
window.addEventListener('pointerup',()=>release(false));
window.addEventListener('pointercancel',()=>release(true));
window.addEventListener('blur',()=>release(true));
window.addEventListener('resize',()=>{release(true);size()});
document.addEventListener('keydown',e=>{
  if(e.isComposing)return;
  const k=e.key;
  if(k==='Escape'){
    if(drag)release(true);else if(panel)dismiss();else if(editing)finish(true);
    return;
  }
  if(panel){
    if(k==='Tab'){
      const all=[...overlay.querySelectorAll('button:not([hidden]),input')],i=all.indexOf(document.activeElement);
      e.preventDefault();all[(i+all.length+(e.shiftKey?-1:1))%all.length]?.focus();return;
    }
    if(panel==='switcher'&&wins().length){
      if(k==='Enter'){e.preventDefault();activate(wins()[pick]);return}
      if(k==='ArrowRight'||k==='ArrowLeft'||e.code==='Backquote'){
        e.preventDefault();pick=(pick+(k==='ArrowLeft'||e.shiftKey?-1:1)+wins().length)%wins().length;refresh();
      }
    }
    if(panel==='launch'&&k==='Enter'&&e.target.id==='query')overlay.querySelector('.launcherApp:not([hidden])')?.click();
    return;
  }
  if(e.target.matches('textarea,input')&&!(e.ctrlKey&&e.code==='Backquote'))return;
  if(editing){
    if(e.ctrlKey&&k.toLowerCase()==='z'){e.preventDefault();return undo()}
    const t=layout().find(o=>o.id===(e.target.dataset.id||selected));
    if(!t)return;
    if(k==='Delete'){selected=t.id;return act('remove')}
    if(k.startsWith('Arrow')){
      e.preventDefault();
      const ox=Number(k==='ArrowRight')-Number(k==='ArrowLeft'),oy=Number(k==='ArrowDown')-Number(k==='ArrowUp');
      if(!e.shiftKey)return changeTile({...t,x:t.x+ox,y:t.y+oy});
      const [mw,mh]=limits[t.kind];
      if(t.kind!=='app'&&t.w+ox>=mw&&t.h+oy>=mh)changeTile({...t,w:t.w+ox,h:t.h+oy});
    }
    return;
  }
  if(k==='?')openPanel('help');
  if(e.ctrlKey&&(k==='ArrowLeft'||k==='ArrowRight')){e.preventDefault();space(1-ws)}
  if(e.ctrlKey&&e.code==='Backquote'){e.preventDefault();openPanel('switcher')}
});
size();
