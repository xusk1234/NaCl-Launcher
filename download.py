import os
import os.path
import urllib.request
import json
import shutil
import logging
import requests
import subprocess
import downloader#ds网页端写的，用的requests
class Download:
    def _get_versions_dict(self):#获取版本字典
        versions_dict={}
        latest_version=self.json['latest']#最新版
        for i in self.json['versions']:
            versions_dict[i['id']]=[i['type'],i['url'],i['time'].split('T')[0],i['sha1']]
        return latest_version,versions_dict
    def _download_file(self,url,path,sha1):#下载单个文件
        dl=downloader.BatchDownloader([[url,path,sha1]],proxies=self.proxies)
        self.downloader.append(dl)
        if dl.start()!=[]:
            err=True
        else:
            err=False
        self.downloader.remove(dl)
        if err:
            raise ValueError(f'从{url}下载到{path}错误') 
    def _download_assets_index(self,url,path,assets,sha1):#下载资源索引
        dl=downloader.BatchDownloader([[url,f'{path}//indexes//{assets}.json',sha1]],proxies=self.proxies)
        self.downloader.append(dl)
        if dl.start()!=[]:
            err=True
        else:
            err=False
        self.downloader.remove(dl)
        if err:
            os.remove(f'{path}//indexes//{assets}.json')
            raise ValueError(f'从{url}下载版本资源索引错误')
    def _download_files(self,l,max_workers):#下载多个文件
        dl=downloader.BatchDownloader(l,proxies=self.proxies)
        a=dl.start(max_workers=max_workers)
        self.downloader.append(dl)
        if dl.start()!=[]:
            err=True
        else:
            err=False
        self.downloader.remove(dl)
        if err:
            raise ValueError(str(a))
    def _get_jars_list(self,json):#获取需要的libraries的jar
        jars=[]
        #l=self._search_libraries(self.mcfloder+"//libraries")
        for i in json['libraries']:
            #有系统版本就找windows版，没有就标记为all
            try:
                ostype=i["rules"][0]['os']['name']
            except KeyError:
                ostype='all'
            if ostype=='all' or ostype=='windows':
                try:
                    jarpath=i['downloads']['classifiers']['natives-windows']['path']
                    jarurl=i['downloads']['classifiers']['natives-windows']['url']
                    jarsha1=i['downloads']['classifiers']['natives-windows']['sha1']
                except Exception:
                    jarpath=i['downloads']['artifact']['path']
                    jarurl=i['downloads']['artifact']['url']
                    jarsha1=i['downloads']['artifact']['sha1']
                jarpath='//'.join(jarpath.split("/"))
                if (not os.path.exists(self.mcfloder+"//libraries//"+jarpath)) and (not jarurl==''):
                    jars.append([jarurl,self.mcfloder+'//libraries//'+jarpath,jarsha1])
        return jars 
    def _get_assets_list(self,version_json):#获取资源文件列表
        assetspath=f"{self.mcfloder}//assets"
        assetsindexname=version_json['assetIndex']['id']
        if not os.path.exists(f"{assetspath}//indexes//{assetsindexname}.json"):#如果不存在
            assetsindexurl=version_json['assetIndex']['url']
            assetsindexsha1=version_json['assetIndex']['sha1']
            self._download_assets_index(assetsindexurl,assetspath,assetsindexname,assetsindexsha1)
        with open(f"{self.mcfloder}//assets//indexes//{assetsindexname}.json", "r") as f:
            assetsindex_json=json.load(f)
        assets=[]
        assets_objects=f"{assetspath}//objects"
        for i in assetsindex_json['objects'].values():#遍历获取需要的资源文件
            object_path=f"{assets_objects}//{i['hash'][0:2]}//{i['hash']}"
            if not os.path.exists(object_path):
                assets.append([f"https://resources.download.minecraft.net/{i['hash'][0:2]}/{i['hash']}",object_path,None])
        return assets
    def _get_libraries_list(self,version_json):
        jarlist=self._get_jars_list(version_json)
        return jarlist
    def __init__(self,mcfloder,max_threading=20,proxies=None,java='java'):
        self.logger=logging.getLogger(__name__)
        #检查.minecraft文件夹是否有效
        if not os.path.isdir(mcfloder):
            raise ValueError('.minecraft文件夹无效')
        self.mcfloder=mcfloder
        self.max_threading=max_threading
        if not os.path.exists(f'{self.mcfloder}//versions.json'):
            self.update_versions_json()
        with open(f'{self.mcfloder}//versions.json','r') as f:
            self.json=json.load(f)
        self.latest_version,self.version_dict=self._get_versions_dict()
        self.downloader=[]
        self.proxies=proxies
        self.java=java
    def update_versions_json(self):#更新版本json并更新versions_dict
        try:
            self._download_file("https://piston-meta.mojang.com/mc/game/version_manifest_v2.json",f'{self.mcfloder}//versions.json',None)
        except ValueError as e:
            raise ValueError('从https://piston-meta.mojang.com/mc/game/version_manifest_v2.json下载版本json错误，错误代码：'+str(e))
    #原版
    def download_version(self,version,versionname=None,path=None,additionnal_files=True):#下载版本
        if path==None:
            path=self.mcfloder+'//versions'
        else:
            additionnal_files=False
        if versionname==None:
            versionname=version#没有设置版本名就用版本
        if os.path.isdir(path+'//'+versionname):
            raise ValueError('版本文件夹已存在')
        jsonurl=self.version_dict.get(version,[None,False])[1]
        jsonsha1=self.version_dict.get(version,[None,None,None,False])[3]
        if not (jsonurl and jsonsha1):
            raise ValueError('版本无效')#如果获取不到就报错
        os.mkdir(path+'//'+versionname)#创建版本文件夹
        self._download_file(jsonurl,f'{path}//{versionname}//{versionname}.json',jsonsha1)#下载json
        with open(f'{path}//{versionname}//{versionname}.json','r')  as f:#获取版本json内容
            version_json=json.load(f)
        #改亿些信息
        version_json['id']=versionname
        version_json['version']=version
        if version_json.get('arguments',None)==None:#如果没有arguments段就创建并添加信息
            version_json['arguments']={}
            version_json['arguments']['game']=version_json["minecraftArguments"]
            del version_json["minecraftArguments"]
            version_json['arguments']['jvm']=['-Djava.library.path=${natives_directory}',
                                              '-Dminecraft.launcher.brand=${launcher_name}',
                                              '-Dminecraft.launcher.version=${launcher_version}',
                                              '-cp ${classpath}']
        with open(f'{path}//{versionname}//{versionname}.json','w')  as f:#将更改写入
            f.write(json.dumps(version_json))
        jarurl=version_json['downloads']['client']['url']
        jarsha1=version_json['downloads']['client']['sha1']
        filelist=[[jarurl,f'{path}//{versionname}//{versionname}.jar',jarsha1]]#下载文件列表
        if additionnal_files:#如果需要补全文件
            filelist+=self._get_libraries_list(version_json)+self._get_assets_list(version_json)
        self._download_files(filelist,self.max_threading)
    #fabric
    def get_fabric_versions(self,minecraft_version):
        #全部版本
        response=requests.get(f"https://meta.fabricmc.net/v2/versions/loader/{minecraft_version}",proxies=self.proxies)
        fabric_versions=response.json()
        if fabric_versions==[]:#如果是空的
            return fabric_versions
        else:
            fabric_loader_info=[]
            for i in fabric_versions:
                if i['loader']['separator']=='.':
                    version=i['loader']['version']
                else:
                    version=i['loader']['version'].split(i['loader']['separator'])[0]#如果不是用.分割就分割再返回
                fabric_loader_info.append([version,i['loader']['stable']])
            return fabric_loader_info
    def download_fabric_version(self,version,fabric_version,versionname=None,additionnal_files=True):
        path=self.mcfloder+'//versions'
        if versionname==None:
            versionname=version+'-fabric_'+fabric_version
        if os.path.isdir(path+'//'+versionname):
            raise ValueError('版本文件夹已存在')
        jsonurl=self.version_dict.get(version,[None,False])[1]
        jsonsha1=self.version_dict.get(version,{None,None,None,False})[3]
        if not (jsonurl and jsonsha1):
            raise ValueError('版本无效')
        os.mkdir(path+'//'+versionname)
        self._download_file(jsonurl,f'{path}//{versionname}//{versionname}.json',jsonsha1)
        #获取fabric需要添加的json
        response=requests.get(f"https://meta.fabricmc.net/v2/versions/loader/{version}/{fabric_version}/profile/json",proxies=self.proxies)
        addition_json=response.json()
        if addition_json==[]:
            raise ValueError(f"从https://meta.fabricmc.net/v2/versions/loader/{version}/{fabric_version}/profile/json获取fabricjson错误") 
        with open(f'{path}//{versionname}//{versionname}.json','r')  as f:
            version_json=json.load(f)
        #修改信息
        version_json['id']=versionname
        version_json['version']=addition_json['inheritsFrom']
        version_json['fabricType']=addition_json['type']
        version_json['mainClass']=addition_json['mainClass']
        version_json['fabricVersion']=fabric_version
        if version_json.get('arguments',None)==None:
            version_json['arguments']={}
            version_json['arguments']['game']=version_json["minecraftArguments"]
            del version_json["minecraftArguments"]
            version_json['arguments']['jvm']=['-Djava.library.path=${natives_directory}',
                                              '-Dminecraft.launcher.brand=${launcher_name}',
                                              '-Dminecraft.launcher.version=${launcher_version}',
                                              '-cp ${classpath}']
        version_json['arguments']['game']+=addition_json['arguments']['game']
        version_json['arguments']['jvm']+=addition_json['arguments']['jvm']
        version_json['arguments']['jvm'][-1]=version_json['arguments']['jvm'][-1].replace(' ','')
        for library in addition_json['libraries']:
            name=library['name']
            name_list=name.split(':')
            name_list=name_list.pop(0).split('.')+name_list
            name_list.append(name_list[-2]+'-'+name_list[-1]+'.jar')
            url=library['url']
            library_path='/'.join(name_list)
            version_json['libraries'].append({'downloads':{"artifact":{'path':library_path,'sha1':library.get('sha1',None),'size':library.get('size',None),'url':url+library_path}},'name':name})
        with open(f'{path}//{versionname}//{versionname}.json','w')  as f:
            f.write(json.dumps(version_json))
        os.mkdir(path+'//'+versionname+'//mods')
        jarurl=version_json['downloads']['client']['url']
        jarsha1=version_json['downloads']['client']['sha1']
        filelist=[[jarurl,f'{path}//{versionname}//{versionname}.jar',jarsha1]]
        if additionnal_files:
            filelist+=self._get_libraries_list(version_json)+self._get_assets_list(version_json)
        self._download_files(filelist,self.max_threading)
    #quilt（跟fabric区别只有链接和一个key，但是quilt的json没有sha1）
    def get_quilt_versions(self,minecraft_version):
        response=requests.get(f"https://meta.quiltmc.org/v3/versions/loader/{minecraft_version}",proxies=self.proxies)
        quilt_versions=response.json()
        if quilt_versions==[]:
            return quilt_versions
        else:
            quilt_loader_info=[]
            for i in quilt_versions:
                if i['loader']['separator']=='.':
                    version=i['loader']['version']
                else:
                    version=i['loader']['version'].split(i['loader']['separator'])[0]
                if 'beta' not in version:
                    stable=True
                else:
                    stable=False
                quilt_loader_info.append([version,stable])
            return quilt_loader_info
    def download_quilt_version(self,version,quilt_version,versionname=None,additionnal_files=True):
        path=self.mcfloder+'//versions'
        if versionname==None:
            versionname=version+'-quilt_'+quilt_version
        if os.path.isdir(path+'//'+versionname):
            raise ValueError('版本文件夹已存在')
        jsonurl=self.version_dict.get(version,[None,False])[1]
        jsonsha1=self.version_dict.get(version,[None,None,None,False])[3]
        if not (jsonurl and jsonsha1):
            raise ValueError('版本无效')
        os.mkdir(path+'//'+versionname)
        self._download_file(jsonurl,f'{path}//{versionname}//{versionname}.json',jsonsha1)
        response=requests.get(f"https://meta.quiltmc.org/v3/versions/loader/{version}/{quilt_version}/profile/json",proxies=self.proxies)
        addition_json=response.json()
        if addition_json==[]:
            raise ValueError(f"从https://meta.quiltmc.org/v3/versions/loader/{version}/{quilt_version}/profile/json获取quiltjson错误") 
        with open(f'{path}//{versionname}//{versionname}.json','r')  as f:
            version_json=json.load(f)
        version_json['id']=versionname
        version_json['version']=addition_json['inheritsFrom']
        version_json['quiltType']=addition_json['type']
        version_json['mainClass']=addition_json['mainClass']
        version_json['quiltVersion']=quilt_version
        if version_json.get('arguments',None)==None:
            version_json['arguments']={}
            version_json['arguments']['game']=version_json["minecraftArguments"]
            del version_json["minecraftArguments"]
            version_json['arguments']['jvm']=['-Djava.library.path=${natives_directory}',
                                              '-Dminecraft.launcher.brand=${launcher_name}',
                                              '-Dminecraft.launcher.version=${launcher_version}',
                                              '-cp ${classpath}']
        version_json['arguments']['game']+=addition_json['arguments']['game']
        version_json['arguments']['jvm']+=addition_json['arguments']['jvm']
        version_json['arguments']['jvm'][-1]=version_json['arguments']['jvm'][-1].replace(' ','')
        for library in addition_json['libraries']:
            name=library['name']
            name_list=name.split(':')
            name_list=name_list.pop(0).split('.')+name_list
            name_list.append(name_list[-2]+'-'+name_list[-1]+'.jar')
            url=library['url']
            library_path='/'.join(name_list)
            version_json['libraries'].append({'downloads':{"artifact":{'path':library_path,'sha1':library.get('sha1',None),'size':library.get('size',None),'url':url+library_path}},'name':name})
        with open(f'{path}//{versionname}//{versionname}.json','w')  as f:
            f.write(json.dumps(version_json))
        os.mkdir(path+'//'+versionname+'//mods')
        jarurl=version_json['downloads']['client']['url']
        jarsha1=version_json['downloads']['client']['sha1']
        filelist=[[jarurl,f'{path}//{versionname}//{versionname}.jar',jarsha1]]
        if additionnal_files:
            filelist+=self._get_libraries_list(version_json)+self._get_assets_list(version_json)
        self._download_files(filelist,self.max_threading)
    #forge
    def get_forge_versions(self,minecraft_version):
        response=requests.get("https://mrnavastar.github.io/ForgeVersionAPI/forge-versions.json",proxies=self.proxies)
        datas=response.json().get(minecraft_version,[])#当前版本
        forge_versions=[]
        if datas==[]:
            return datas
        else:
            for data in datas:
                version=data['id']
                version_type=data['type']
                forge_versions.append([version,version_type])
            return forge_versions
    def download_forge_version(self,version,forge_version,versionname=None,additionnal_files=True,clean_install_files=True):
        path=self.mcfloder+'//versions'
        if versionname==None:
            versionname=version+'-forge_'+forge_version
        if os.path.isdir(path+'//'+versionname):
            raise ValueError('版本文件夹已存在')
        jsonurl=self.version_dict.get(version,[None,False])[1]
        jsonsha1=self.version_dict.get(version,[None,None,None,False])[3]
        if not (jsonurl and jsonsha1):
            raise ValueError('版本无效')
        os.mkdir(path+'//'+versionname)
        os.mkdir(path+'//'+versionname+'//'+'Forgeinstaller')#创建安装器临时文件夹
        version_json_l=[jsonurl,f'{path}//{versionname}//{versionname}.json',jsonsha1]
        forge_installer_l=[f'https://maven.minecraftforge.net/net/minecraftforge/forge/{version}-{forge_version}/forge-{version}-{forge_version}-installer.jar',
                           f'{path}//{versionname}//Forgeinstaller//forge-{version}-{forge_version}-installer.jar',None]
        self._download_files([version_json_l,forge_installer_l],self.max_threading)#下载版本json和forge安装器
        with open(f'{path}//{versionname}//Forgeinstaller//launcher_profiles.json','+a') as lp:#创建launcher_profiles.json防止报错
            lp.write('{\"profiles\": {}}')
        java_arguments=[self.java,
                        '-jar',f'{path}//{versionname}//Forgeinstaller//forge-{version}-{forge_version}-installer.jar','--installClient',f"{path}//{versionname}//Forgeinstaller"]
        if not self.proxies == None:
            http=self.proxies['http'].split(':')
            https=self.proxies['https'].split(':')
            java_arguments=[self.java,f'-Dhttp.proxyHost={http[1].replace("//","")}',f'-Dhttp.proxyPort={http[2]}',f'-Dhttps.proxyHost={https[1].replace("//","")}',f'-Dhttps.proxyPort={https[2]}',
                            '-jar',f'{path}//{versionname}//Forgeinstaller//forge-{version}-{forge_version}-installer.jar','--installClient',f"{path}//{versionname}//Forgeinstaller"]
        result=subprocess.run(java_arguments,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,cwd=path+'//'+versionname+'//'+'Forgeinstaller')#运行安装器
        out=result.stdout#输出
        if ('Successfully installed client into launcher.\nYou can delete this installer file now if you wish' in out):#如果成功
            self.logger.debug(out)
            self.logger.info('使用forge安装器安装成功')
        else:#失败
            err_info='使用forge安装器安装失败'+out
            self.logger.warning(err_info)
            raise ValueError(err_info)
        shutil.copytree(f'{path}//{versionname}//Forgeinstaller//libraries',f'{self.mcfloder}//libraries',dirs_exist_ok=True)#移动libraries文件夹
        shutil.copy(f'{path}//{versionname}//Forgeinstaller//versions//{version}//{version}.jar',f"{path}//{versionname}//{versionname}.jar")#移动版本jar
        with open(f'{path}//{versionname}//{versionname}.json','r')  as f:#原版json
            version_json=json.load(f)
        with open(f'{path}//{versionname}//Forgeinstaller//versions//{version}-forge-{forge_version}//{version}-forge-{forge_version}.json','r') as aj:#需要添加的json
            addition_json=json.load(aj)
        #修改json
        version_json['id']=versionname
        version_json['version']=addition_json['inheritsFrom']
        version_json['forgeType']=addition_json['type']
        version_json['mainClass']=addition_json['mainClass']
        version_json['forgeVersion']=forge_version
        if version_json.get('arguments',None)==None:
            version_json['arguments']={}
            version_json['arguments']['game']=version_json["minecraftArguments"].split(' ')
            del version_json["minecraftArguments"]
            version_json['arguments']['jvm']=['-Djava.library.path=${natives_directory}',
                                              '-Dminecraft.launcher.brand=${launcher_name}',
                                              '-Dminecraft.launcher.version=${launcher_version}',
                                              '-cp ${classpath}']
        version_json['arguments']['game']+=addition_json.get('arguments',{}).get('game',[])
        version_json['arguments']['jvm']+=addition_json.get('arguments',{}).get('jvm',[])
        for library in addition_json['libraries']:
            name=library['name']
            artifact=library.get('downloads',{}).get('artifact',{})
            jpath=artifact.get('path','')
            url=artifact.get('url','')
            if (not url.endswith('.jar')) and url!='':
                url+=jpath
            version_json['libraries'].append({'downloads':{"artifact":{'path':jpath,'sha1':artifact.get('sha1',None),'size':artifact.get('size',None),'url':url}},'name':name})
        with open(f'{path}//{versionname}//{versionname}.json','w')  as f:#写入修改
            f.write(json.dumps(version_json))
        if clean_install_files:#清理
            shutil.rmtree(path+'//'+versionname+'//'+'Forgeinstaller')
        filelist=[]
        if additionnal_files:
            filelist+=self._get_libraries_list(version_json)+self._get_assets_list(version_json)
            self._download_files(filelist,self.max_threading)#补全文件
    #neoforge
    def get_neoforge_versions(self,minecraft_version):
        response=requests.get('https://maven.neoforged.net/api/maven/versions/releases/net/neoforged/neoforge',proxies=self.proxies)
        datas=response.json().get('versions',[])#版本列表
        mvl=(minecraft_version+'.0').split('.')#添加.0防止只有两位的版本，分割来判断
        neoforge_versions=[]
        if datas==[]:
            return datas
        else:
            for data in datas:
                neoforge_version=data.split('.')
                if (minecraft_version in data) or (mvl[1]==neoforge_version[0] and mvl[2]==neoforge_version[1]):#如果需要的版本（第一个为26.x的判断，第二个为1.x的判断）
                    print(mvl,neoforge_version)
                    if 'beta' in data:
                        stable=False
                    else:
                        stable=True
                    neoforge_versions.append([data,stable])
            return neoforge_versions
    def download_neoforge_version(self,version,neoforge_version,versionname=None,additionnal_files=True,clean_install_files=True):
        path=self.mcfloder+'//versions'
        if versionname==None:
            versionname=version+'-neoforge_'+neoforge_version
        if os.path.isdir(path+'//'+versionname):
            raise ValueError('版本文件夹已存在')
        jsonurl=self.version_dict.get(version,[None,False])[1]
        jsonsha1=self.version_dict.get(version,[None,None,None,False])[3]
        if not (jsonurl and jsonsha1):
            raise ValueError('版本无效')
        os.mkdir(path+'//'+versionname)
        os.mkdir(path+'//'+versionname+'//'+'NeoForgeinstaller')#创建安装器临时文件夹
        version_json_l=[jsonurl,f'{path}//{versionname}//{versionname}.json',jsonsha1]
        forge_installer_l=[f'https://maven.neoforged.net/releases/net/neoforged/neoforge/{neoforge_version}/neoforge-{neoforge_version}-installer.jar',
                           f'{path}//{versionname}//NeoForgeinstaller//neoforge-{neoforge_version}-installer.jar',None]
        self._download_files([version_json_l,forge_installer_l],self.max_threading)#下载版本json和neoforge安装器
        with open(f'{path}//{versionname}//NeoForgeinstaller//launcher_profiles.json','+a') as lp:#创建launcher_profiles.json防止报错
            lp.write('{\"profiles\": {}}')
        java_arguments=[self.java,
                        '-jar',f'{path}//{versionname}//NeoForgeinstaller//neoforge-{neoforge_version}-installer.jar','--installClient',f"{path}//{versionname}//NeoForgeinstaller"]
        if not self.proxies == None:
            http=self.proxies['http'].split(':')
            https=self.proxies['https'].split(':')
            java_arguments=[self.java,f'-Dhttp.proxyHost={http[1].replace("//","")}',f'-Dhttp.proxyPort={http[2]}',f'-Dhttps.proxyHost={https[1].replace("//","")}',f'-Dhttps.proxyPort={https[2]}',
                            '-jar',f'{path}//{versionname}//NeoForgeinstaller//neoforge-{neoforge_version}-installer.jar','--installClient',f"{path}//{versionname}//NeoForgeinstaller"]
        result=subprocess.run(java_arguments,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,cwd=path+'//'+versionname+'//'+'NeoForgeinstaller')#运行安装器
        out=result.stdout#输出
        if ('Successfully installed client into launcher.\nYou can delete this installer file now if you wish' in out):#如果成功
            self.logger.debug(out)
            self.logger.info('使用neoforge安装器安装成功')
        else:#失败
            err_info='使用neoforge安装器安装失败'+out
            self.logger.warning(err_info)
            raise ValueError(err_info)
        shutil.copytree(f'{path}//{versionname}//NeoForgeinstaller//libraries',f'{self.mcfloder}//libraries',dirs_exist_ok=True)#移动libraries文件夹
        shutil.copy(f'{path}//{versionname}//NeoForgeinstaller//versions//{version}//{version}.jar',f"{path}//{versionname}//{versionname}.jar")#移动版本jar
        with open(f'{path}//{versionname}//{versionname}.json','r')  as f:#原版json
            version_json=json.load(f)
        with open(f'{path}//{versionname}//NeoForgeinstaller//versions//neoforge-{neoforge_version}//neoforge-{neoforge_version}.json','r') as aj:#需要添加的json
            addition_json=json.load(aj)
        #修改json
        version_json['id']=versionname
        version_json['version']=addition_json['inheritsFrom']
        version_json['neoforgeType']=addition_json['type']
        version_json['mainClass']=addition_json['mainClass']
        version_json['neoforgeVersion']=neoforge_version
        if version_json.get('arguments',None)==None:
            version_json['arguments']={}
            version_json['arguments']['game']=version_json["minecraftArguments"].split(' ')
            del version_json["minecraftArguments"]
            version_json['arguments']['jvm']=['-Djava.library.path=${natives_directory}',
                                              '-Dminecraft.launcher.brand=${launcher_name}',
                                              '-Dminecraft.launcher.version=${launcher_version}',
                                              '-cp ${classpath}']
        version_json['arguments']['game']+=addition_json.get('arguments',{}).get('game',[])
        version_json['arguments']['jvm']+=addition_json.get('arguments',{}).get('jvm',[])
        for library in addition_json['libraries']:
            name=library['name']
            artifact=library.get('downloads',{}).get('artifact',{})
            jpath=artifact.get('path','')
            url=artifact.get('url','')
            if (not url.endswith('.jar')) and url!='':
                url+=jpath
            version_json['libraries'].append({'downloads':{"artifact":{'path':jpath,'sha1':artifact.get('sha1',None),'size':artifact.get('size',None),'url':url}},'name':name})
        with open(f'{path}//{versionname}//{versionname}.json','w')  as f:#写入修改
            f.write(json.dumps(version_json))
        if clean_install_files:#清理
            shutil.rmtree(path+'//'+versionname+'//'+'NeoForgeinstaller')
        filelist=[]
        if additionnal_files:
            filelist+=self._get_libraries_list(version_json)+self._get_assets_list(version_json)
            self._download_files(filelist,self.max_threading)#补全文件