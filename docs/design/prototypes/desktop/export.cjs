// node export.cjs <new output file> — portable review copy, without a server.
const fs = require('node:fs');
const path = require('node:path');
const read = name => fs.readFileSync(path.join(__dirname, name), 'utf8');
const root = path.resolve(__dirname, '../../../..');
const distro = process.env.AUTO_OS_DISTRO_ROOT || [path.resolve(root, '../auto-os-distro'),
  'D:/autostack/auto-os-distro'].find(p => fs.existsSync(path.join(p,'branding/shared/backgrounds')));
if (!process.argv[2] || !distro) throw Error('需要新的输出文件名和 auto-os-distro 发行素材');
const js = read('desktop.js');
const data = {};
function pack(key, file) {
  data[key] = fs.readFileSync(file).toString('base64');
}
for(const t of ['tea','thunder']){
  pack('wall/'+t, path.join(distro, 'branding/shared/backgrounds/aunix-'+t+'.png'));
}
pack('wall/tide',path.join(root,'assets/aunix/basalt-tide-wallpaper-v1.png'));
// Only embed the two theme sets used by this study.
const registry = js.match(/const apps\s*=\s*\{([^}]+)\}/)?.[1];
if (!registry) throw Error('没有找到原型应用列表');
const names = Array.from(registry.matchAll(/(?:^|,)\s*'?([\w-]+)'?\s*:/g), match=>match[1]);
if (!names.length) throw Error('没有找到应用图标');
for(const mode of ['light','dark']){
  for(const stem of names) pack(mode+'/'+stem,path.join(root,'assets/icons',mode,stem+'.png'));
}
const resources = `window.packed = ${JSON.stringify(data)};
for (const key of Object.keys(packed)) {
  const bytes = Uint8Array.from(atob(packed[key]), ch => ch.charCodeAt(0));
  packed[key] = URL.createObjectURL(new Blob([bytes],{type:'image/png'}));
}`;
const html = read('index.html')
  .replace('<link rel="stylesheet" href="desktop.css">', () => '<style>'+read('desktop.css')+'</style>')
  .replace('<script src="icons.js"></script>', () => '<script>'+resources+'\n'+read('icons.js')+'</script>')
  .replace('<script src="desktop.js"></script>', () => '<script>'+js+'</script>');
fs.writeFileSync(process.argv[2],html,{flag:'wx'});
console.log('已打包',Object.keys(data).length,'项原始素材');
