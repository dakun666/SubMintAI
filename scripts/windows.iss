; Compile the extracted Windows package with ISCC /DSourceDir=... /DOutputDir=...
#define Version "0.2.0"

[Setup]
AppId=SubMintAI
AppName=SubMintAI
AppVersion={#Version}
DefaultDirName={localappdata}\Programs\SubMintAI
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
DisableProgramGroupPage=yes
DisableWelcomePage=no
WizardStyle=modern
OutputDir={#OutputDir}
OutputBaseFilename=SubMintAI-{#Version}-windows-x64
SetupIconFile={#SourceDir}\app\SubMintAI.ico
UninstallDisplayIcon={app}\app\SubMintAI.ico
Compression=lzma2
SolidCompression=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "zh"; MessagesFile: "compiler:Default.isl"

[LangOptions]
zh.LanguageName=简体中文
zh.LanguageID=$0804

[Messages]
en.WelcomeLabel2=Setup will install [name/ver] for your Windows account. An internet connection is required to download Python and application dependencies. Speech models are downloaded separately.
zh.SetupAppTitle=安装程序
zh.SetupWindowTitle=安装 %1
zh.SelectLanguageTitle=选择安装语言
zh.SelectLanguageLabel=请选择安装时使用的语言。
zh.WelcomeLabel1=欢迎安装 [name]
zh.WelcomeLabel2=安装程序将为当前 Windows 用户安装 [name/ver]，需要联网下载 Python 和应用依赖。语音识别模型可在安装后单独下载。
zh.ClickNext=点击“下一步”继续，或点击“取消”退出。
zh.ButtonBack=< 上一步(&B)
zh.ButtonNext=下一步(&N) >
zh.ButtonInstall=安装(&I)
zh.ButtonFinish=完成(&F)
zh.ButtonCancel=取消
zh.ButtonOK=确定
zh.ButtonYes=是(&Y)
zh.ButtonNo=否(&N)
zh.ButtonWizardBrowse=浏览(&R)...
zh.ButtonNewFolder=新建文件夹(&M)
zh.WizardSelectDir=选择安装位置
zh.SelectDirDesc=将 [name] 安装到哪里？
zh.SelectDirLabel3=安装程序将把 [name] 安装到以下文件夹。
zh.SelectDirBrowseLabel=点击“下一步”继续，或点击“浏览”选择其他文件夹。
zh.BrowseDialogTitle=选择文件夹
zh.BrowseDialogLabel=请选择一个文件夹，然后点击“确定”。
zh.DirExistsTitle=文件夹已存在
zh.DirExists=文件夹 %1 已存在。是否继续安装到此文件夹？
zh.DiskSpaceMBLabel=至少需要 [mb] MB 可用空间。
zh.DiskSpaceGBLabel=至少需要 [gb] GB 可用空间。
zh.WizardReady=准备安装
zh.ReadyLabel1=准备在此电脑上安装 [name]。
zh.ReadyLabel2a=点击“安装”继续，或点击“上一步”检查设置。
zh.ReadyLabel2b=点击“安装”继续。
zh.ReadyMemoDir=安装位置
zh.WizardPreparing=正在准备安装
zh.WizardInstalling=正在安装
zh.InstallingLabel=请稍候，正在安装 [name]。
zh.StatusCreateDirs=正在创建文件夹…
zh.StatusExtractFiles=正在解压文件…
zh.StatusCreateIcons=正在创建快捷方式…
zh.StatusSavingUninstall=正在保存卸载信息…
zh.FinishedHeadingLabel=[name] 安装完成
zh.FinishedLabel=已安装 [name]，可从开始菜单启动。
zh.FinishedLabelNoIcons=已安装 [name]。
zh.ErrorTitle=错误
zh.ConfirmTitle=确认
zh.ExitSetupTitle=退出安装
zh.ExitSetupMessage=安装尚未完成。确定退出吗？
zh.UninstallAppTitle=卸载
zh.UninstallAppFullTitle=卸载 %1
zh.ConfirmUninstall=确定卸载 %1 吗？模型、个人设置和字幕成品将保留。
zh.WizardUninstalling=正在卸载
zh.UninstallStatusLabel=正在从此电脑移除 %1，请稍候。
zh.StatusUninstalling=正在卸载 %1…
zh.UninstalledAll=已卸载 %1。
zh.UninstalledMost=已卸载 %1，部分文件已保留。

[CustomMessages]
en.Dependencies=Downloading and installing Python dependencies. This may take several minutes…
zh.Dependencies=正在联网下载并安装 Python 依赖，可能需要几分钟…
en.Failure=SubMintAI installation is incomplete
zh.Failure=SubMintAI 安装未完成
en.Retry=Check your connection and free disk space, then run Setup again. To see details, run install.cmd in the installation folder.
zh.Retry=请检查网络连接和磁盘空间，然后重新运行安装程序。如需查看详细错误，请运行安装目录中的 install.cmd。

[Files]
Source: "{#SourceDir}\skills\submint\SKILL.md"; DestDir: "{app}\skills\submint"; Flags: ignoreversion
Source: "{#SourceDir}\app\*.py"; DestDir: "{app}\app"; Flags: ignoreversion
Source: "{#SourceDir}\app\SubMintAI.ico"; DestDir: "{app}\app"; Flags: ignoreversion
Source: "{#SourceDir}\app\chevron.svg"; DestDir: "{app}\app"; Flags: ignoreversion
Source: "{#SourceDir}\app\check.svg"; DestDir: "{app}\app"; Flags: ignoreversion
Source: "{#SourceDir}\app\subtitle_policy.toml"; DestDir: "{app}\app"; Flags: ignoreversion
Source: "{#SourceDir}\scripts\bootstrap.ps1"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "{#SourceDir}\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\README*.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\PLATFORM.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\requirements*.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\install.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\install.cmd"; DestDir: "{app}"; Flags: ignoreversion; AfterInstall: InstallRuntime

[Icons]
Name: "{userprograms}\SubMintAI"; Filename: "{app}\.submint\Scripts\pythonw.exe"; Parameters: "-X utf8 ""{app}\app\subtitle_gui.py"""; WorkingDir: "{app}"; IconFilename: "{app}\app\SubMintAI.ico"; Check: RuntimeReady

[UninstallDelete]
Type: filesandordirs; Name: "{app}\app\__pycache__"
Type: filesandordirs; Name: "{app}\.submint"; Check: OwnRuntime

[Code]
var
  Ready: Boolean;

procedure InstallRuntime;
var
  InstallerCode: Integer;
begin
  WizardForm.StatusLabel.Caption := CustomMessage('Dependencies');
  Ready := Exec(ExpandConstant('{cmd}'), '/D /C .\install.cmd', ExpandConstant('{app}'),
                SW_HIDE, ewWaitUntilTerminated, InstallerCode);
  Ready := Ready and (InstallerCode = 0)
           and FileExists(ExpandConstant('{app}\.submint\Scripts\pythonw.exe'))
           and FileExists(ExpandConstant('{app}\.submint\Scripts\submint.cmd'));
  if not Ready then
    Log(Format('install.cmd failed or launchers missing (code %d)', [InstallerCode]));
end;

function RuntimeReady: Boolean;
begin
  Result := Ready;
end;

function OwnRuntime: Boolean;
begin
  { UninstallDelete checks run before Setup copies files or invokes install.cmd. }
  Result := not DirExists(ExpandConstant('{app}\.submint'));
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpFinished) and not Ready then begin
    WizardForm.FinishedHeadingLabel.Caption := CustomMessage('Failure');
    WizardForm.FinishedLabel.Caption := CustomMessage('Retry');
  end;
end;

function GetCustomSetupExitCode: Integer;
begin
  if Ready then Result := 0 else Result := 10;
end;
