const fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const root=__dirname;
const zig=process.env.ZIG_EXE||path.join(root,'.toolchain/ziglang/zig.exe');
// Rebuild on every invocation so tests cannot accidentally execute a stale binary.
module.exports=async function build(){
  execFileSync(zig,['c++','-target','wasm32-freestanding','-ffreestanding','-nostdlib','-fno-exceptions','-fno-rtti','-O2',
    '-I',path.join(root,'wasm-include'),'-Wl,--no-entry',...['reset','sample','raw','median','active','fault','pending','recovery_warning','severity','status','count','fan','output'].map(n=>'-Wl,--export='+n),path.join(root,'temperature_runner.cpp'),'-o',path.join(root,'temperature_runner.wasm')],{stdio:'inherit',env:{...process.env,ZIG_GLOBAL_CACHE_DIR:path.join(root,'.cache/global'),ZIG_LOCAL_CACHE_DIR:path.join(root,'.cache/local')}});
  return (await WebAssembly.instantiate(fs.readFileSync(path.join(root,'temperature_runner.wasm')))).instance.exports;
};
