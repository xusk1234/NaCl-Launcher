# NaCl-Launcher
NaCl Launcher — Neat Anvil Craft Launcher

一个mc启动器
launch：

传入.minecraft文件夹路径、版本文件夹名（loader:mod加载器（str,None），username:离线启动用户名（str,Player)，launchername:启动器名字(str,AMinecraftLauncher），launcherversion：启动器版本（str，0.0.0),isolation:版本隔离(bool，false),online：在线（bool，false）online_info（{'xuid':'null','clientid':'null'}，xuid、clientid自己填写)）

check_natives函数用于检查和补全原生库

launch函数获取启动命令

具体看注释
