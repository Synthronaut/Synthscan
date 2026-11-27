"""Exercise production Inno card handlers without installing files or input.

The silent harness uses the real component definitions and card code. It calls
their event handlers internally; it never sends mouse/keyboard input, launches
the game, creates an app directory or registers an uninstall entry.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.build_installer import compiler

ROOT=Path(__file__).resolve().parents[1]
CHECKS=r'''
procedure RequireState(Condition: Boolean; const Detail: String);
begin
  if not Condition then begin
    SaveStringsToUTF8File(ExpandConstant('{param:REPORT|}'),['FAILED: '+Detail+LastTextMeasure],False);
    RaiseException('Card interaction failed: '+Detail);
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var I: Integer; SourceButton: TNewButton; Report: String;
begin
  if CurStep<>ssInstall then exit;
  RequireState(ShouldSkipPage(wpSelectTasks),'additional tasks page is skipped');
  RequireState(ShouldSkipPage(wpSelectComponents),'stock checklist page is skipped');
#ifdef ValidationBuild
  RequireState(not WizardIsTaskSelected('startup'),'test startup remains off');
  RequireState(not WizardIsTaskSelected('desktop'),'test desktop shortcut remains off');
#else
  RequireState(WizardIsTaskSelected('startup'),'normal startup defaults on');
  RequireState(WizardIsTaskSelected('desktop'),'normal desktop shortcut defaults on');
#endif
  for I:=0 to 2 do begin
    case I of
      0:SourceButton:=WizardForm.BackButton;
      1:SourceButton:=WizardForm.NextButton;
      2:SourceButton:=WizardForm.CancelButton;
    end;
    RequireState(NavigationTarget(I)=SourceButton,'navigation route');
    RequireState(NavigationButtons[I].TabStop,'keyboard navigation target');
  end;
  RequireState(ContentFits(WizardForm.WelcomeLabel1.Caption,WizardForm.WelcomeLabel1.Font,WizardForm.WelcomeLabel1.Width,WizardForm.WelcomeLabel1.Height),'welcome heading fits');
  RequireState(ContentFits(WizardForm.WelcomeLabel2.Caption,WizardForm.WelcomeLabel2.Font,WizardForm.WelcomeLabel2.Width,WizardForm.WelcomeLabel2.Height),'welcome body fits');
  RequireState(ContentFits(Headings[0].Caption,Headings[0].Font,Headings[0].Width,Headings[0].Height),'page heading fits');
  RequireState(ContentFits(Subheadings[0].Caption,Subheadings[0].Font,Subheadings[0].Width,Subheadings[0].Height),'page subtitle fits');
  RequireState(not AssuranceBodies[0].AutoSize,'bounded assurance body');
  RequireState(not AssuranceTitles[0].AutoSize,'bounded assurance heading');
  RequireState(TextFits(AssuranceBodies[0]),'wrapped assurance body');
  RequireState(TextFits(AssuranceTitles[0]),'wrapped assurance heading');
  RequireState(AssuranceBodies[0].Left+AssuranceBodies[0].Width<=AssuranceBodies[0].Parent.ClientWidth,'assurance right edge');
  RequireState(AssuranceBodies[0].Top+AssuranceBodies[0].Height<=AssuranceBodies[0].Parent.ClientHeight,'assurance bottom edge');

  // Verify default Complete mode and visual bounds for both cards
  SelectInstallMode(True);
  CurPageChanged(ModulesPage.ID);
  RequireState(WizardForm.NextButton.Caption='Install SynthScan','setup page installs directly');
  RequireState(WizardIsComponentSelected('mining_recognition'),'complete defaults OCR on');
  RequireState(WizardIsComponentSelected('mining_tools'),'complete includes core features');
  RequireState(WizardIsComponentSelected('people'),'complete includes people');
  for I:=0 to 1 do begin
    RequireState(TextFits(CardDescriptions[I]),'readable description '+CardIds[I]);
    RequireState(CardDescriptions[I].Top+CardDescriptions[I].Height<=CardBadges[I].Top-ScaleY(4),'description stays above badge '+CardIds[I]);
    RequireState(TextFits(CardTitles[I]),'readable title '+CardIds[I]);
    RequireState(TextFits(CardBadges[I]),'readable badge '+CardIds[I]);
    RequireState(Cards[I].Left+Cards[I].Width<=Cards[I].Parent.ClientWidth,'card right edge '+CardIds[I]);
    RequireState(Cards[I].Top+Cards[I].Height<=Cards[I].Parent.ClientHeight,'card bottom edge '+CardIds[I]);
  end;

  // Test clicking every sub-element on Card 1 (Standard No OCR) switches exclusively to No-OCR
  ToggleCard(CardPaint[1]);
  RequireState(not WizardIsComponentSelected('mining_recognition'),'no-OCR excludes OCR');
  RequireState(WizardIsComponentSelected('mining_tools') and WizardIsComponentSelected('people') and WizardIsComponentSelected('patch_prep'),'no-OCR keeps all non-OCR tools');
  RequireState(Pos('Selected',CardButtons[1].Caption)>0,'no-OCR selected pill');
  RequireState(Pos('Click to choose',CardButtons[0].Caption)>0,'complete dimmed pill');
  RequireState(CardTitles[0].Font.Color=$00827D76,'dimmed complete title');
  RequireState(CardTitles[1].Font.Color=$00FFFFFF,'bright no-OCR title');

  // Test clicking title/desc/badge/icon/button on Card 0 restores Complete mode
  ToggleCard(CardTitles[0]);
  RequireState(WizardIsComponentSelected('mining_recognition'),'title switches to complete');
  ToggleCard(CardDescriptions[1]);
  RequireState(not WizardIsComponentSelected('mining_recognition'),'description switches to no-OCR');
  ToggleCard(CardBadges[0]);
  RequireState(WizardIsComponentSelected('mining_recognition'),'badge switches to complete');
  ToggleCard(CardIcons[1]);
  RequireState(not WizardIsComponentSelected('mining_recognition'),'icon switches to no-OCR');
  ToggleCard(CardButtons[0]);
  RequireState(WizardIsComponentSelected('mining_recognition'),'button restores complete');

  Report:=ExpandConstant('{param:REPORT|}');
  RequireState(Report<>'','missing report destination');
  RequireState(SaveStringsToUTF8File(Report,['{"passed":true,"option_cards":2,"two_option_install":true,"no_ocr_omits_recognition":true,"inactive_state_dimmed":true,"surface_width":'+IntToStr(ModulesPage.SurfaceWidth)+',"surface_height":'+IntToStr(ModulesPage.SurfaceHeight)+',"columns":'+IntToStr(GridColumns)+',"rows":'+IntToStr(GridRows)+',"pages":'+IntToStr(FeaturePageCount)+'}'],False),'save report');
end;
'''


def verify(output):
    source=(ROOT/'installer/SynthScan-Modular.iss').read_text(encoding='utf-8')
    types=source.split('[Types]',1)[1].split('[Components]',1)[0]
    components=source.split('[Components]',1)[1].split('[Tasks]',1)[0]
    tasks=source.split('[Tasks]',1)[1].split('[Files]',1)[0]
    messages=source.split('[Messages]',1)[1].split('[Code]',1)[0]
    if 'disablereadypage=yes' not in {line.strip().lower() for line in source.splitlines()}:raise ValueError('The separate ready page must remain disabled')
    with tempfile.TemporaryDirectory(prefix='SynthScan-card-tests-') as temporary:
        folder=Path(temporary);report=folder/'result.json'
        script=folder/'cards.iss'
        script.write_text('''[Setup]
AppName=SynthScan Card Interaction Test
AppVersion=1
AppId=SynthScan-Card-Interaction-Test
DefaultDirName={tmp}\\SynthScan-card-test
CreateAppDir=no
Uninstallable=no
PrivilegesRequired=lowest
WizardStyle=modern dark polar includetitlebar hidebevels
WizardBackColor=#10151D
WizardSizePercent=150,150
DisableWelcomePage=no
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
OutputDir='''+str(folder)+'''
OutputBaseFilename=CardTest
[Types]
'''+types+'\n[Components]\n'+components+'\n[Tasks]\n'+tasks+'\n[Messages]\n'+messages+'\n[Code]\n#include "'+str(ROOT/'installer/FeatureCards.iss')+'"\n'+CHECKS,encoding='utf-8-sig')
        cases=[]
        for mode in ('validation','public'):
            compiled=subprocess.run([str(compiler()),'/Q','/DSelectionTestBuild=1',*(['/DValidationBuild=1'] if mode=='validation' else []),str(script)],capture_output=True,text=True)
            if compiled.returncode:raise ValueError(compiled.stdout+compiled.stderr)
            sizes=((2240,1222),(1680,945),(1152,648),(1024,768)) if mode=='validation' else ((2240,1222),)
            for width,height in sizes:
                report.unlink(missing_ok=True)
                process=subprocess.Popen([str(folder/'CardTest.exe'),'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-','/WIDTH='+str(width),'/HEIGHT='+str(height),'/REPORT='+str(report)],creationflags=0x08000000)
                try:code=process.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    subprocess.run(['taskkill.exe','/PID',str(process.pid),'/T','/F'],capture_output=True,creationflags=0x08000000)
                    raise
                if code:raise ValueError(str((mode,width,height))+': '+(report.read_text(encoding='utf-8-sig') if report.exists() else 'No report'))
                value=json.loads(report.read_text(encoding='utf-8-sig'));value.update(width=width,height=height,mode=mode);cases.append(value)
        value=dict(passed=True,resolutions=cases)
        if output:Path(output).write_text(json.dumps(value,indent=2),encoding='utf-8')
        return value


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output');args=parser.parse_args()
    print(json.dumps(verify(args.output),indent=2))
