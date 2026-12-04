; Installer Clipper Hebat (issue #91, bagian 3 dari #43). Dibuat oleh GitHub Actions
; (.github/workflows/installer.yml); dikompilasi dengan Inno Setup 6.
;
;   iscc /DAppVersion=0.5.0 /DSourceDir=staging /DUvDir=uv installer\ClipperHebat.iss
;
; SourceDir = isi rilis (git archive) + .clipper-version.json; UvDir = folder berisi uv.exe.
; Installer hanya membawa kode app + uv (+-25 MB). Python, library (+-0,8 GB tanpa GPU NVIDIA,
; +-2,8 GB dengan CUDA) dan FFmpeg diunduh saat pemasangan oleh `python -m clipper.install setup`,
; yang menulis progresnya ke file status yang dibaca halaman progres di bawah.

#ifndef AppVersion
  #define AppVersion "0.0.0-dev"
#endif
#ifndef SourceDir
  #define SourceDir "staging"
#endif
#ifndef UvDir
  #define UvDir "uv"
#endif

[Setup]
AppId={{7599BBBC-04C1-49F4-9CF3-92EE5C3D2C13}
AppName=Clipper Hebat
AppVersion={#AppVersion}
AppVerName=Clipper Hebat {#AppVersion}
AppPublisher=Ahe
AppSupportURL=https://github.com/mfanwar04/Clipper-Ahe
DefaultDirName={localappdata}\Programs\ClipperHebat
DisableProgramGroupPage=yes
DisableDirPage=no
; per pengguna, tanpa admin (Update app bisa menimpa file app)
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
; library + Python + FFmpeg yang diunduh saat pemasangan (perkiraan dengan CUDA)
ExtraDiskSpaceRequired=3221225472
; app (atau server lama) sedang berjalan = minta ditutup dulu (clipper.install.hold_mutex)
AppMutex=ClipperHebatApp
SetupIconFile={#SourceDir}\backend\clipper\assets\app-icon.ico
UninstallDisplayIcon={app}\backend\clipper\assets\app-icon.ico
UninstallDisplayName=Clipper Hebat
OutputDir=Output
OutputBaseFilename=ClipperHebat-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
LanguageDetectionMethod=uilanguage
ShowLanguageDialog=no
CloseApplications=no
; Inno 6.7+ menyalakan RedirectionGuard secara bawaan; dengan PrivilegesRequired=lowest pengaman itu
; terwarisi ke proses anak (Exec), sehingga uv tidak boleh melewati junction versi minor Python yang
; dibuatnya sendiri ("untrusted mount point", os error 448) di Windows 11 baru (#104).
RedirectionGuard=no

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "id"; MessagesFile: "Indonesian.isl"

[CustomMessages]
en.OpenApp=Open Clipper Hebat now
id.OpenApp=Buka Clipper Hebat sekarang
en.StepTitle=Installing Python, libraries and FFmpeg
id.StepTitle=Memasang Python, library dan FFmpeg
en.StepDesc=Needs the internet. 5-30 minutes, depending on the connection.
id.StepDesc=Butuh internet. 5-30 menit, tergantung kecepatan internet.
en.Preparing=Preparing Python...
id.Preparing=Menyiapkan Python...
en.Elapsed=elapsed
id.Elapsed=berjalan
en.Cancelling=Cancelling...
id.Cancelling=Membatalkan...
en.ConfirmCancel=Stop installing? Clipper Hebat cannot be used until this step finishes. Run the installer again later to continue.
id.ConfirmCancel=Hentikan pemasangan? Clipper Hebat belum bisa dipakai sebelum langkah ini selesai. Jalankan installer lagi nanti untuk melanjutkan.
en.Failed=Installing the libraries failed:%n%n%1%n%nDetails: %2%n%nTry again?
id.Failed=Pemasangan library gagal:%n%n%1%n%nRincian: %2%n%nCoba lagi?
en.Unknown=The installer step stopped unexpectedly.
id.Unknown=Langkah pemasangan berhenti tanpa pesan.
en.NotFinished=Clipper Hebat is not ready yet: the libraries were not installed. Run ClipperHebat-Setup.exe again (with internet) to finish.
id.NotFinished=Clipper Hebat belum siap dipakai: library belum terpasang. Jalankan ClipperHebat-Setup.exe lagi (dengan internet) untuk menyelesaikannya.
en.NotFinishedCancelled=Installing was stopped, so Clipper Hebat is not ready yet. Run ClipperHebat-Setup.exe again to finish.
id.NotFinishedCancelled=Pemasangan dihentikan, jadi Clipper Hebat belum siap dipakai. Jalankan ClipperHebat-Setup.exe lagi untuk menyelesaikannya.
en.AskDeleteData=Also delete your projects, clips and settings?%n%nYes = they go to the Recycle Bin.%nNo = they stay on this laptop and are used again if you reinstall Clipper Hebat.
id.AskDeleteData=Hapus juga proyek, klip dan pengaturan Anda?%n%nYa = dipindah ke Recycle Bin.%nTidak = tetap tersimpan di laptop ini dan dipakai lagi bila Clipper Hebat dipasang ulang.

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#UvDir}\uv.exe"; DestDir: "{app}\tools\uv"; Flags: ignoreversion

[Icons]
Name: "{autodesktop}\Clipper Hebat"; Filename: "{app}\backend\.venv\Scripts\pythonw.exe"; Parameters: "-m clipper app"; WorkingDir: "{app}"; IconFilename: "{app}\backend\clipper\assets\app-icon.ico"; AppUserModelID: "ClipperHebat"
Name: "{autoprograms}\Clipper Hebat"; Filename: "{app}\backend\.venv\Scripts\pythonw.exe"; Parameters: "-m clipper app"; WorkingDir: "{app}"; IconFilename: "{app}\backend\clipper\assets\app-icon.ico"; AppUserModelID: "ClipperHebat"

[Run]
Filename: "{app}\backend\.venv\Scripts\pythonw.exe"; Parameters: "-m clipper app"; WorkingDir: "{app}"; Description: "{cm:OpenApp}"; Flags: postinstall nowait skipifsilent; Check: LibsReady

[Code]
var
  LibsOk: Boolean;
  LibsCancelled: Boolean;
  CancelAsked: Boolean;
  DeleteData: Boolean;
  RestoreTimer: LongWord;
  RestoreTicks: Integer;

function SetEnvironmentVariable(lpName, lpValue: String): BOOL;
  external 'SetEnvironmentVariableW@kernel32.dll stdcall';

function GetTickCount(): DWord;
  external 'GetTickCount@kernel32.dll stdcall';

function WinSetTimer(hWnd: HWND; nIDEvent, uElapse: LongWord; lpTimerFunc: LongWord): LongWord;
  external 'SetTimer@user32.dll stdcall';

function WinKillTimer(hWnd: HWND; uIDEvent: LongWord): BOOL;
  external 'KillTimer@user32.dll stdcall';

function WinIsIconic(hWnd: HWND): BOOL;
  external 'IsIconic@user32.dll stdcall';

function WinShowWindow(hWnd: HWND; nCmdShow: Integer): BOOL;
  external 'ShowWindow@user32.dll stdcall';

function WinSetForegroundWindow(hWnd: HWND): BOOL;
  external 'SetForegroundWindow@user32.dll stdcall';

function WinGetWindow(hWnd: HWND; uCmd: LongWord): HWND;
  external 'GetWindow@user32.dll stdcall';

const
  WIN_SW_RESTORE = 9;
  WIN_GW_OWNER = 4;
  RESTORE_TICKS = 10;  { 10 x 300 ms: hanya saat wizard baru terbuka, bukan bila pengguna sendiri meminimize }

{ Setelah SmartScreen ("Run anyway") wizard kadang terbuka minimize di taskbar (#108): pulihkan
  jendelanya (dan jendela pemiliknya, yang memegang tombol taskbar) lalu bawa ke depan. }
procedure RestoreWizard(H: LongWord; Msg: LongWord; IdEvent: LongWord; Time: LongWord);
var Owner: HWND;
begin
  RestoreTicks := RestoreTicks + 1;
  Owner := WinGetWindow(WizardForm.Handle, WIN_GW_OWNER);
  if Owner <> 0 then
    if WinIsIconic(Owner) then WinShowWindow(Owner, WIN_SW_RESTORE);
  if WinIsIconic(WizardForm.Handle) then
  begin
    WinShowWindow(WizardForm.Handle, WIN_SW_RESTORE);
    WinSetForegroundWindow(WizardForm.Handle);
  end;
  if RestoreTicks >= RESTORE_TICKS then
    WinKillTimer(0, RestoreTimer);
end;

procedure InitializeWizard();
begin
  RestoreTicks := 0;
  RestoreTimer := WinSetTimer(0, 0, 300, CreateCallback(@RestoreWizard));
end;

function LibsReady(): Boolean;
begin
  Result := LibsOk;
end;

function LangCode(): String;
begin
  if ActiveLanguage = 'id' then Result := 'id' else Result := 'en';
end;

function TwoDigits(N: Integer): String;
begin
  Result := IntToStr(N);
  if N < 10 then Result := '0' + Result;
end;

function FmtDur(Ms: Cardinal): String;
var S: Integer;
begin
  S := Ms div 1000;
  Result := TwoDigits(S div 60) + ':' + TwoDigits(S mod 60);
  if S >= 3600 then Result := IntToStr(S div 3600) + ':' + TwoDigits((S mod 3600) div 60) + ':' + TwoDigits(S mod 60);
end;

{ Batal selama langkah library: tandai saja; python melihat file .batal lalu berhenti dengan rapi }
procedure CancelClick(Sender: TObject);
begin
  if not CancelAsked then
    if MsgBox(CustomMessage('ConfirmCancel'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      CancelAsked := True;
end;

function TailOf(const FileName: String; Count: Integer): String;
var Lines: TArrayOfString; I, First: Integer;
begin
  Result := '';
  if not LoadStringsFromFile(FileName, Lines) then Exit;
  First := GetArrayLength(Lines) - Count;
  if First < 0 then First := 0;
  for I := First to GetArrayLength(Lines) - 1 do
    Result := Result + Lines[I] + #13#10;
end;

{ Satu percobaan; hasil: 'done', 'cancelled', atau 'error' + pesan di ErrorText }
function RunLibraryStep(Page: TOutputProgressWizardPage; var ErrorText: String): String;
var
  App, Tmp, StatusFile, CancelFile, ExitFile, RunLog, Params: String;
  Lines: TArrayOfString;
  ResultCode, I, Pct: Integer;
  Start: Cardinal;
  Seen, CancelSent: Boolean;
begin
  App := ExpandConstant('{app}');
  Tmp := ExpandConstant('{tmp}');
  StatusFile := Tmp + '\status.txt';
  CancelFile := StatusFile + '.batal';
  ExitFile := Tmp + '\keluar.txt';
  RunLog := Tmp + '\uv-run.txt';
  DeleteFile(StatusFile); DeleteFile(CancelFile); DeleteFile(ExitFile);
  ErrorText := '';
  Result := 'error';

  { Python dan cache uv di folder app (drive pilihan pengguna, bukan C:); diwarisi proses anak }
  SetEnvironmentVariable('UV_CACHE_DIR', App + '\tools\uv-cache');
  SetEnvironmentVariable('UV_PYTHON_INSTALL_DIR', App + '\tools\python');
  SetEnvironmentVariable('UV_PYTHON_PREFERENCE', 'only-managed');

  Params := '/c ""' + App + '\tools\uv\uv.exe" run --no-project --python 3.12 python -m clipper.install setup'
    + ' --root "' + App + '" --status "' + StatusFile + '" --lang ' + LangCode()
    + ' > "' + RunLog + '" 2>&1 || echo gagal > "' + ExitFile + '""';
  if not Exec(ExpandConstant('{cmd}'), Params, App + '\backend', SW_HIDE, ewNoWait, ResultCode) then
  begin
    ErrorText := SysErrorMessage(ResultCode);
    Exit;
  end;

  Start := GetTickCount;
  Seen := False;
  CancelSent := False;
  while True do
  begin
    for I := 1 to 4 do
    begin
      Sleep(100);
      Page.SetProgress(Page.ProgressBar.Position, 1000);  { memproses pesan Windows (tombol Batal) }
    end;
    if CancelAsked and not CancelSent then
    begin
      SaveStringToFile(CancelFile, '1', False);
      CancelSent := True;
    end;
    if LoadStringsFromFile(StatusFile, Lines) and (GetArrayLength(Lines) >= 4) then
    begin
      Seen := True;
      Pct := StrToIntDef(Copy(Lines[0], 1, Pos('.', Lines[0]) - 1), 0) * 10
        + StrToIntDef(Copy(Lines[0], Pos('.', Lines[0]) + 1, 1), 0);
      if CancelSent then Page.SetText(CustomMessage('Cancelling'), Lines[2])
      else Page.SetText(Lines[1], Lines[2]);
      Page.SetProgress(Pct, 1000);
      if Lines[3] <> 'running' then
      begin
        Result := Lines[3];
        for I := 4 to GetArrayLength(Lines) - 1 do
          ErrorText := ErrorText + Lines[I] + #13#10;
        Exit;
      end;
    end
    else if not Seen then
      Page.SetText(CustomMessage('Preparing'), CustomMessage('Elapsed') + ' ' + FmtDur(GetTickCount - Start));
    if FileExists(ExitFile) then
    begin
      { proses berhenti; status terakhir mungkin baru saja ditulis }
      if LoadStringsFromFile(StatusFile, Lines) and (GetArrayLength(Lines) >= 4) and (Lines[3] <> 'running') then
        Continue;
      if CancelSent then Result := 'cancelled'
      else ErrorText := TailOf(RunLog, 12);
      Exit;
    end;
  end;
end;

procedure InstallLibraries();
var
  Page: TOutputProgressWizardPage;
  State, ErrorText: String;
  OldCancel: TNotifyEvent;
begin
  LibsOk := False;
  Page := CreateOutputProgressPage(CustomMessage('StepTitle'), CustomMessage('StepDesc'));
  Page.Show;
  OldCancel := WizardForm.CancelButton.OnClick;
  WizardForm.CancelButton.OnClick := @CancelClick;
  try
    while True do
    begin
      CancelAsked := False;
      WizardForm.CancelButton.Enabled := True;
      State := RunLibraryStep(Page, ErrorText);
      WizardForm.CancelButton.Enabled := False;
      if State = 'done' then
      begin
        LibsOk := True;
        Break;
      end;
      if State = 'cancelled' then
      begin
        LibsCancelled := True;
        Break;
      end;
      if ErrorText = '' then ErrorText := CustomMessage('Unknown');
      Log('Langkah library gagal: ' + ErrorText);
      if SuppressibleMsgBox(FmtMessage(CustomMessage('Failed'), [ErrorText, ExpandConstant('{app}\pasang-log.txt')]),
                            mbError, MB_RETRYCANCEL, IDCANCEL) <> IDRETRY then
        Break;
    end;
  finally
    WizardForm.CancelButton.OnClick := OldCancel;
    Page.Hide;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    InstallLibraries();
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  { Batal = bukan masalah internet, jadi pesannya lain (#108) }
  if (CurPageID = wpFinished) and not LibsOk then
    if LibsCancelled then
      WizardForm.FinishedLabel.Caption := CustomMessage('NotFinishedCancelled')
    else
      WizardForm.FinishedLabel.Caption := CustomMessage('NotFinished');
end;

{ --- uninstall --- }
{ Soal data ditanyakan sesudah konfirmasi "Are you sure ... remove" (InitializeUninstall datang sebelum
  konfirmasi itu, #108), tepat sebelum file dihapus. }
procedure AskAboutData();
begin
  DeleteData := SuppressibleMsgBox(CustomMessage('AskDeleteData'), mbConfirmation,
                                   MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES;
end;

procedure RemoveIfExists(const Path: String);
begin
  if DirExists(Path) then DelTree(Path, True, True, True)
  else if FileExists(Path) then DeleteFile(Path);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  App, Py: String;
  ResultCode: Integer;
  F: TFindRec;
begin
  App := ExpandConstant('{app}');
  if CurUninstallStep = usUninstall then
    AskAboutData();
  if (CurUninstallStep = usUninstall) and DeleteData then
  begin
    { juga data yang sudah dipindah ke drive lain (lokasi-data.json); ke Recycle Bin }
    Py := App + '\backend\.venv\Scripts\python.exe';
    if FileExists(Py) then
      Exec(Py, '-m clipper.install remove-data --root "' + App + '"', App + '\backend', SW_HIDE,
           ewWaitUntilTerminated, ResultCode);
  end;
  if CurUninstallStep = usPostUninstall then
  begin
    { yang dibuat sesudah pemasangan: library, Python, FFmpeg, cache, Remotion, file dari Update app }
    RemoveIfExists(App + '\backend');
    RemoveIfExists(App + '\tools');
    RemoveIfExists(App + '\remotion');
    RemoveIfExists(App + '\frontend');
    RemoveIfExists(App + '\docs');
    RemoveIfExists(App + '\installer');
    RemoveIfExists(App + '\.github');
    RemoveIfExists(App + '\.claude');
    RemoveIfExists(App + '\.clipper-version.json');
    RemoveIfExists(App + '\pemasangan.json');
    RemoveIfExists(App + '\pasang-log.txt');
    RemoveIfExists(App + '\.gitattributes');
    RemoveIfExists(App + '\.gitignore');
    if FindFirst(App + '\*.*', F) then
    try
      repeat
        if (F.Attributes and FILE_ATTRIBUTE_DIRECTORY = 0) and
           ((CompareText(ExtractFileExt(F.Name), '.bat') = 0) or (CompareText(ExtractFileExt(F.Name), '.md') = 0)) then
          DeleteFile(App + '\' + F.Name);
      until not FindNext(F);
    finally
      FindClose(F);
    end;
    if DeleteData then
    begin
      RemoveIfExists(App + '\data');  { python tidak ada / gagal: hapus folder data bawaan }
      RemoveIfExists(App + '\lokasi-data.json');
    end;
    RemoveDir(App);  { hanya bila sudah kosong (data yang disimpan tetap ada) }
  end;
end;
