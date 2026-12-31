import json
import hashlib
import uuid
import zipfile
import os
import os.path
import shutil
import logging
class Launch():
    def _get_jars(self):
        jars=[]#-cp参数
        self.natives=[]#需要解压dll到natives的jar
        for i in self.json['libraries']:
            self.logger.debug("当前jar:"+str(i))
            #有系统版本就找windows版，没有就标记为all
            try:
                ostype=i["rules"][0]['os']['name']
            except KeyError:
                ostype='all'
            if ostype=='all' or ostype=='windows':
                try:
                    jar=i['downloads']['classifiers']['natives-windows']['path']
                except Exception:
                    jar=i['downloads']['artifact']['path']
                jar='//'.join(jar.split("/"))
                jars.append(self.mcfloder+'//libraries//'+jar)
                #如果带natives标签的加入natives列表
                native=False
                if jar.lower().endswith('-natives-windows.jar'):
                    native=True
                if native:
                    l=i['name'].split(':')
                    self.natives.append([jar,l[0],l[1]])
        jars.append(f"{self.mcfloder}//versions//{self.flodername}//{self.flodername}.jar")
        return jars
    def _get_jvm_arguments(self):#jvm参数
        cp=';'.join(list(dict.fromkeys(self.jars)))
        jvm=[]
        if self.loader==None:
            self.logger.info("尝试使用arguments内的jvm参数")
            try:
                for i in self.json['arguments']['jvm']:
                    self.logger.debug("当前jvm参数"+str(i))
                    if type(i)==dict:
                        for rule in i["rules"]:
                            ostype=rule['os']
                            if list(ostype.keys())[0]=='name':#如果为系统类型
                                if ostype[list(ostype.keys())[0]]=='windows':
                                    need=True
                                else:
                                    need=False
                            elif list(ostype.keys())[0]=='arch':#如果为架构
                                if ostype[list(ostype.keys())[0]]=='x86':
                                    need=True
                                else:
                                    need=False
                        if need:#如果需要这个jar
                                if type(i['value'])==list:
                                    for v in i['value']:
                                        jvm.append(v)
                                elif type(i['value'])==str:
                                        jvm.append(i['value'])
                    elif type(i)==str:
                        if '$' in i:
                            jvm.append(i.replace('${natives_directory}',f"{self.mcfloder}//versions//{self.flodername}//{self.flodername}-natives").
                                                replace('${launcher_name}',self.launchername).
                                                replace('${launcher_version}',self.launcherversion).
                                                replace('${classpath}',cp).
                                                replace('${library_directory}',f"{self.mcfloder}//libraries").
                                                replace('${classpath_separator}',';').
                                                replace('${version_name}',self.id))#如果为参数就用一坨replace替换为正确信息(后三个为neoforge的)
                        else:
                            jvm.append(i)#否则直接加入列表
            except KeyError:
                nativespath=f"{self.mcfloder}//versions//{self.flodername}//{self.flodername}-natives"
                jvm=[f"-Djava.library.path={nativespath} -Dminecraft.launcher.brand={self.launchername} -Dminecraft.launcher.version={self.launcherversion} -cp {cp}"]
                self.logger.info("无arguments，手动拼接jvm参数")
        return jvm
    def _get_game_arguments(self):#获取游戏相关参数
        game=[]
        self.logger.info("尝试使用arguments内minecraft参数")
        try:
            argument=self.json['arguments']['game']
        except KeyError:
            argument=[self.json['minecraftArguments']]
            self.logger.info("无arguments，使用minecraftArguments内的minecraft参数")
        for i in argument:
            self.logger.debug("当前minecraft参数"+str(i))
            if type(i)==dict:
                pass
            elif type(i)==str:
                if '$' in i:
                    if not self.isolation:#是否有开版本隔离
                        game.append(i.replace('${auth_player_name}',self.username).
                                    replace('${version_name}',self.id).
                                    replace('${game_directory}',self.mcfloder).
                                    replace('${assets_root}',f'{self.mcfloder}//assets').
                                    replace('${assets_index_name}',str(self.assets)).
                                    replace('${auth_uuid}',self.uuid).
                                    replace('${auth_access_token}',self.access_token).
                                    replace('${user_type}',self.user_type).
                                    replace('${version_type}',self.launchername).
                                    replace('${clientid}',self.clientid).
                                    replace('${auth_xuid}',self.auth_xuid))#用一坨replace替换参数
                    else:
                        game.append(i.replace('${auth_player_name}',self.username).
                                    replace('${version_name}',self.id).
                                    replace('${game_directory}',f"{self.mcfloder}//versions//{self.id}").#加入隔离后的目录
                                    replace('${assets_root}',f'{self.mcfloder}//assets').
                                    replace('${assets_index_name}',str(self.assets)).
                                    replace('${auth_uuid}',self.uuid).
                                    replace('${auth_access_token}',self.access_token).
                                    replace('${user_type}',self.user_type).
                                    replace('${version_type}',self.launchername).
                                    replace('${clientid}',self.clientid).
                                    replace('${auth_xuid}',self.auth_xuid))#用一坨replace替换参数
                        #直接append了不然还得想变量名
                else:
                    game.append(i)
        return game
    def _get_uuid(self):#获取uuid
        if self.online:#在线
            pass
        elif self.username!=None:#离线
            digest = hashlib.md5(("OfflinePlayer:" + self.username).encode("utf-8")).digest()
            u = str(uuid.UUID(bytes=digest, version=3))
        return u
    def __init__(self,mcfloder:str,
                 flodername:str,
                 loader:str=None,
                 username:str=None,
                 isolation:bool=False,
                 online:bool=False,
                 xuid:str='null',
                 clientid:str='null',
                 user_uuid:str='null',
                 launchername:str="AMinecraftLauncher",
                 launcherversion:str='0.0.0'):
        self.logger=logging.getLogger(__name__)
        #检查.minecraft文件夹是否有效
        if not os.path.isdir(mcfloder):
            raise ValueError('.minecraft文件夹无效')
        self.mcfloder=mcfloder
        self.flodername=flodername
        self.loader=loader
        self.username=username
        self.launchername=launchername
        self.launcherversion=launcherversion
        self.isolation=isolation
        self.online=online
        if self.username==None:
            self.username="Player"
            self.logger.warning("未设置用户名，使用Player")
        if self.online:
            self.user_type='msa'
        else:
            self.user_type='legacy'
        self.auth_xuid=xuid
        self.clientid=clientid
        #获取json及版本号
        try:
            with open(f"{self.mcfloder}//versions//{self.flodername}//{self.flodername}.json","r") as f:
                self.json=json.load(f)
                self.logger.info("获取到版本json")
        except FileNotFoundError:
            raise ValueError('未找到该版本')
        self.type=self.json['type']#游戏版本类型
        self.javaVersion=self.json['javaVersion']['majorVersion']#java版本
        self.mainClass=self.json['mainClass']#主类名
        self.id=self.json['id']#游戏版本名称
        self.assets=self.json['assets']
        if not self.online and user_uuid=='null':#如果为离线且无uuid
            self.uuid=self._get_uuid()
        else:#有uuid
            self.uuid=user_uuid
        self.access_token=self.uuid#token直接用uuid
        self.natives_check=False
    def launch(self):#获取启动参数
        #获取参数
        if not self.natives_check:
            self.jars=self._get_jars()
        self.jvm=self._get_jvm_arguments()
        self.game=self._get_game_arguments()
        return ' '.join(self.jvm)+' '+self.mainClass+' '+' '.join(self.game)
    def check_natives(self):#检查natives文件夹
        self.logger.info("开始检查natives文件夹")
        self.jars=self._get_jars()
        path=f"{self.mcfloder}//versions//{self.id}//{self.id}-natives"
        if not os.path.isdir(path):
            os.mkdir(path)#没有就创建
            self.logger.info("创建natives文件夹")
        filelist=os.listdir(path)
        if not len(filelist)==len(self.natives):#如果文件数量不对
            self.logger.info("开始补全natives")
            self.logger.debug("当前目录有："+str(filelist))
            for nativejar in self.natives:
                with zipfile.ZipFile(f'{self.mcfloder}//libraries//{nativejar[0]}') as z:
                    dlls=[]#jar里的dll
                    for name in z.namelist():
                        if name.lower().endswith('.dll'):
                            dlls.append(name)#检索dll并加入列表
                    for dll in dlls:
                        if not dll.split("/")[-1] in filelist:
                            self.logger.debug(f"当前需要解压到atives的jar:{str(nativejar[0])},dll:{dll}")
                            #复制dll
                            with z.open(dll) as f, open(path+"//"+dll.split('/')[-1], "wb") as out:
                                shutil.copyfileobj(f, out)
        self.natives_check=True