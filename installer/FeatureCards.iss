// Required visual standards: ../DESIGN.md. Keep text short and controls generous.
type
  TGradientVertex=record X,Y:Integer;Red,Green,Blue,Alpha:Word;end;
  TGradientVertices=array[0..1] of TGradientVertex;
  TGradientRect=record UpperLeft,LowerRight:Cardinal;end;
var
  ModulesPage: TWizardPage;
  FeaturePages: array[0..0] of TWizardPage;
  CardIds: array[0..1] of String;
  Cards: array[0..1] of TPanel;
  CardPaint: array[0..1] of TBitmapImage;
  CardButtons: array[0..1] of TBitmapButton;
  CardTitles: array[0..1] of TLabel;
  CardDescriptions: array[0..1] of TLabel;
  CardBadges: array[0..1] of TLabel;
  CardIcons: array[0..1] of TLabel;
  CardSelected: array[0..1] of Boolean;
  SelectionLabels: array[0..0] of TNewStaticText;
  Headings,Subheadings: array[0..0] of TNewStaticText;
  AssuranceTitles,AssuranceBodies: array[0..0] of TLabel;
  NavigationButtons: array[0..2] of TBitmapButton;
  GridColumns,GridRows: Integer;
  CardGridTop: Integer;
  FeaturePageCount: Integer;
  NoticeReserve: Integer;
  LastTextMeasure: String;

function GetSystemMetrics(Index: Integer): Integer;
  external 'GetSystemMetrics@user32.dll stdcall';
function CreateRoundRectRgn(X1,Y1,X2,Y2,W,H: Integer): NativeUInt;
  external 'CreateRoundRectRgn@gdi32.dll stdcall';
function SetWindowRgn(Window,Region: NativeUInt; Redraw: Boolean): Integer;
  external 'SetWindowRgn@user32.dll stdcall';
function SelectClipRgn(DC,Region: NativeUInt): Integer;
  external 'SelectClipRgn@gdi32.dll stdcall';
function DeleteObject(Obj: NativeUInt): Boolean;
  external 'DeleteObject@gdi32.dll stdcall';
function SelectObject(DC,Obj:NativeUInt):NativeUInt;
  external 'SelectObject@gdi32.dll stdcall';
function DrawTextW(DC: NativeUInt; Text: String; Count: Integer;var Bounds: TRect;Flags: Cardinal): Integer;
  external 'DrawTextW@user32.dll stdcall';
function GradientFill(DC:NativeUInt;var Vertices:TGradientVertices;VertexCount:Cardinal;var Mesh:TGradientRect;MeshCount,Mode:Cardinal):Boolean;
  external 'GradientFill@msimg32.dll stdcall';
function PostMessageW(Window:NativeUInt;Msg:Cardinal;WParam:NativeUInt;LParam:NativeInt):Boolean;
  external 'PostMessageW@user32.dll stdcall';

function BlendColor(First,Last: TColor;Position,Total: Integer): TColor;
var R,G,B: Integer;
begin
  if Total<=0 then Total:=1;
  R:=(First and 255)+((Last and 255)-(First and 255))*Position div Total;
  G:=((First shr 8) and 255)+(((Last shr 8) and 255)-((First shr 8) and 255))*Position div Total;
  B:=((First shr 16) and 255)+(((Last shr 16) and 255)-((First shr 16) and 255))*Position div Total;
  Result:=R+(G shl 8)+(B shl 16);
end;

procedure PaintPill(Button: TBitmapButton;const Caption: String;Background,Fill,Border,Ink: TColor);
begin
  Button.Caption:=Caption;Button.BackColor:=Background;
  with Button.Bitmap do begin
    Width:=Button.Width-4;Height:=Button.Height-4;
    Canvas.Brush.Color:=Background;Canvas.Pen.Color:=Background;Canvas.Rectangle(0,0,Width,Height);
    Canvas.Brush.Color:=Fill;Canvas.Pen.Color:=Border;Canvas.Pen.Width:=1;
    Canvas.RoundRect(0,0,Width,Height,ScaleX(16),ScaleY(16));
    Canvas.Font.Name:='Segoe UI Semibold';Canvas.Font.PixelsPerInch:=WizardForm.Font.PixelsPerInch;Canvas.Font.Size:=10;Canvas.Font.Color:=Ink;
    Canvas.Brush.Style:=bsClear;
    Canvas.TextOut((Width-Canvas.TextWidth(Caption)) div 2,(Height-Canvas.TextHeight(Caption)) div 2,Caption);
    Canvas.Brush.Style:=bsSolid;
  end;
  Button.Invalidate;
end;

function NavigationTarget(Index:Integer):TNewButton;
begin
  Result:=nil;
  case Index of
    0:Result:=WizardForm.BackButton;
    1:Result:=WizardForm.NextButton;
    2:Result:=WizardForm.CancelButton;
  end;
end;

procedure NavigationClick(Sender:TObject);
var Target:TNewButton;
begin
  Target:=NavigationTarget(TComponent(Sender).Tag);
  if Target<>nil then if Target.Enabled then PostMessageW(Target.Handle,$00F5,0,0);
end;

procedure SyncNavigation;
var Caption: String;
begin
  NavigationButtons[0].Visible:=WizardForm.BackButton.Visible;NavigationButtons[0].Enabled:=WizardForm.BackButton.Enabled;
  NavigationButtons[1].Visible:=WizardForm.NextButton.Visible;NavigationButtons[1].Enabled:=WizardForm.NextButton.Enabled;
  NavigationButtons[2].Visible:=WizardForm.CancelButton.Visible;NavigationButtons[2].Enabled:=WizardForm.CancelButton.Enabled;
  Caption:=WizardForm.NextButton.Caption;StringChangeEx(Caption,'&','',True);
  PaintPill(NavigationButtons[0],#$2190+'  Back',$001D1510,$002B2118,$005D4833,$00D6C6B1);
  PaintPill(NavigationButtons[1],Caption,$001D1510,$00EDD89A,$00EDD89A,$00291E10);
  PaintPill(NavigationButtons[2],'Cancel',$001D1510,$001D1510,$001D1510,$00B4A493);
end;

procedure RefreshCards;
var I: Integer; FullOcr: Boolean; Fill,TopFill,Border,Ink: TColor; Clip: NativeUInt; Vertices: TGradientVertices; Mesh: TGradientRect;
begin
  FullOcr := WizardIsComponentSelected('mining_recognition');
  CardSelected[0] := FullOcr;
  CardSelected[1] := not FullOcr;
  for I := 0 to 1 do begin
    if CardSelected[I] then begin
      if I=0 then begin
        Fill:=$00141B24; TopFill:=$00253243; Border:=$006BC9FF; Ink:=$00FFFFFF;
      end else begin
        Fill:=$001D1510; TopFill:=$002E2318; Border:=$00EDD89A; Ink:=$00FFFFFF;
      end;
      CardButtons[I].Caption := #$2713+' Selected';
    end else begin
      Fill:=$001B1816; TopFill:=$0024211E; Border:=$003B3732; Ink:=$00827D76;
      CardButtons[I].Caption := 'Click to choose';
    end;
    Cards[I].Color := Fill;
    with CardPaint[I].Bitmap do begin
      Width := CardPaint[I].Width; Height := CardPaint[I].Height;
      Canvas.Brush.Color := $001D1510; Canvas.Pen.Color := $001D1510;
      Canvas.Rectangle(0,0,Width,Height);
      Clip:=CreateRoundRectRgn(ScaleX(2),ScaleY(2),Width-ScaleX(2),Height-ScaleY(2),ScaleX(22),ScaleY(22));
      SelectClipRgn(Canvas.Handle,Clip);
      Canvas.Pen.Width:=1;
      Vertices[0].X:=0;Vertices[0].Y:=0;
      Vertices[0].Red:=(TopFill and 255) shl 8;Vertices[0].Green:=((TopFill shr 8) and 255) shl 8;Vertices[0].Blue:=((TopFill shr 16) and 255) shl 8;Vertices[0].Alpha:=0;
      Vertices[1].X:=Width;Vertices[1].Y:=Height;
      Vertices[1].Red:=(Fill and 255) shl 8;Vertices[1].Green:=((Fill shr 8) and 255) shl 8;Vertices[1].Blue:=((Fill shr 16) and 255) shl 8;Vertices[1].Alpha:=0;
      Mesh.UpperLeft:=0;Mesh.LowerRight:=1;
      if not GradientFill(Canvas.Handle,Vertices,2,Mesh,1,1) then begin Canvas.Brush.Color:=Fill;Canvas.Rectangle(0,0,Width,Height);end;
      SelectClipRgn(Canvas.Handle,0);DeleteObject(Clip);
      Canvas.Brush.Style:=bsClear; Canvas.Pen.Color := Border; Canvas.Pen.Width:=1;
      if CardSelected[I] then Canvas.Pen.Width:=ScaleX(3);
      Canvas.RoundRect(ScaleX(2),ScaleY(2),Width-ScaleX(2),Height-ScaleY(2),ScaleX(22),ScaleY(22));
      Canvas.Brush.Style:=bsSolid;
      if I=0 then begin
        // Amber banner & badge zone for screen reading (DESIGN.md)
        if CardSelected[I] then Canvas.Brush.Color:=$006BC9FF else Canvas.Brush.Color:=$003B3732;
        Canvas.Pen.Color:=Canvas.Brush.Color; Canvas.Pen.Width:=1;
        if Height<ScaleY(220) then begin
          Canvas.RoundRect(ScaleX(16),Height-ScaleY(34),Width-ScaleX(16),Height-ScaleY(8),ScaleX(8),ScaleY(8));
          Canvas.Ellipse(ScaleX(14),ScaleY(8),ScaleX(42),ScaleY(36));
        end else begin
          Canvas.RoundRect(ScaleX(18),Height-ScaleY(44),Width-ScaleX(18),Height-ScaleY(14),ScaleX(10),ScaleY(10));
          Canvas.Ellipse(ScaleX(16),ScaleY(12),ScaleX(56),ScaleY(52));
        end;
      end else if CardSelected[I] then begin
        Canvas.Pen.Color:=$00EDD89A; Canvas.Pen.Width:=ScaleX(2);
        Canvas.MoveTo(ScaleX(24),ScaleY(3)); Canvas.LineTo(Width-ScaleX(24),ScaleY(3));
      end;
    end;
    CardTitles[I].Font.Color := Ink;
    if CardSelected[I] then PaintPill(CardButtons[I],#$2713+' Selected',BlendColor(TopFill,Fill,25,CardPaint[I].Height),$00443C20,$007B7950,$00DAF2B2)
    else PaintPill(CardButtons[I],'Click to choose',BlendColor(TopFill,Fill,25,CardPaint[I].Height),$002B2723,$00413A33,$00918A82);
    CardButtons[I].Caption:=CardTitles[I].Caption+' — '+CardButtons[I].Caption;
    if CardSelected[I] then begin
      CardIcons[I].Font.Color := $00FFE59A;
      CardDescriptions[I].Font.Color := $00DAC5AE;
      CardBadges[I].Font.Color := $00D1BA9C;
      if I=0 then begin
        CardIcons[I].Font.Color := $001E1B14;
        CardBadges[I].Font.Color := $001E1B14;
      end;
    end else begin
      CardIcons[I].Font.Color := $006B6660;
      CardDescriptions[I].Font.Color := $00736F68;
      CardBadges[I].Font.Color := $006B6660;
    end;
    CardPaint[I].Invalidate;
  end;
  if FullOcr then
    SelectionLabels[0].Caption := 'Mode: Complete SynthScan   •   Everything included + Local Mining OCR'
  else
    SelectionLabels[0].Caption := 'Mode: Standard (No OCR)   •   Everything included, zero OCR tools installed';
end;

function ContentFits(const Text: String;Font:TFont;Width,Height:Integer): Boolean;
var Bitmap: TBitmap;Bounds:TRect;Measured:Integer;OldFont:NativeUInt;MeasuredText:String;
begin
  Bitmap:=TBitmap.Create;
  try
    MeasuredText:=TrimRight(Text);
    Bitmap.Width:=1;Bitmap.Height:=1;
    OldFont:=SelectObject(Bitmap.Canvas.Handle,Font.Handle);
    Bounds.Left:=0;Bounds.Top:=0;Bounds.Right:=Width;Bounds.Bottom:=0;
    Measured:=DrawTextW(Bitmap.Canvas.Handle,MeasuredText,Length(MeasuredText),Bounds,$00000C10);
    SelectObject(Bitmap.Canvas.Handle,OldFont);
    LastTextMeasure:=' requested='+IntToStr(Width)+'x'+IntToStr(Height)+' measured='+IntToStr(Bounds.Right)+'x'+IntToStr(Bounds.Bottom)+' font='+Font.Name+' '+IntToStr(Font.Size)+' ppi='+IntToStr(Font.PixelsPerInch)+' height='+IntToStr(Font.Height)+' text='+Text;
    Result:=((MeasuredText='') or (Measured>0)) and (Bounds.Bottom<=Height) and (Bounds.Right<=Width);
  finally Bitmap.Free;end;
end;

function TextFits(LabelText:TLabel):Boolean;
begin
  Result:=ContentFits(LabelText.Caption,LabelText.Font,LabelText.Width,LabelText.Height);
end;

procedure SelectInstallMode(FullOcr: Boolean);
var Chosen: String;
begin
  Chosen := 'core,synthstrings,mining_tools,blueprints,item_finder,server_hud,server_history,people,piracy,missions,hangars,daylight,acceptance,patch_prep';
  if FullOcr then Chosen := Chosen + ',mining_recognition'
  else Chosen := Chosen + ',!mining_recognition';
  WizardSelectComponents(Chosen);
  RefreshCards;
end;

procedure ToggleCard(Sender: TObject);
var I: Integer;
begin
  I := TComponent(Sender).Tag;
  SelectInstallMode(I=0);
end;

function CardLabel(Parent: TWinControl; const Text: String; X,Y,W,H,Size,Index: Integer; Color: TColor): TLabel;
begin
  Result := TLabel.Create(WizardForm); Result.Parent := Parent;
  Result.SetBounds(X,Y,W,H); Result.AutoSize := False;
  Result.Caption := Text; Result.WordWrap := True; Result.Transparent := True;
  Result.Font.Name := 'Segoe UI'; Result.Font.Size := Size; Result.Font.Color := Color;
  Result.ShowAccelChar := False; Result.Tag := Index;
  Result.Cursor := crHandPoint; Result.OnClick := @ToggleCard;
end;

procedure AddOptionCard(Index: Integer; const Id,Title,Description,Badge,Icon: String; Compact: Boolean);
var W,H,X,Y,Gap,CardH: Integer;
begin
  CardIds[Index] := Id;
  Gap := ScaleX(20);
  W := (ModulesPage.SurfaceWidth - Gap) div 2;
  CardH := ModulesPage.SurfaceHeight - ScaleY(CardGridTop) - NoticeReserve - ScaleY(14);
  H := CardH;
  X := Index * (W + Gap);
  Y := ScaleY(CardGridTop);
  Cards[Index] := TPanel.Create(WizardForm); Cards[Index].Parent := ModulesPage.Surface;
  Cards[Index].SetBounds(X,Y,W,H); Cards[Index].BevelOuter := bvNone;
  Cards[Index].StyleElements := []; Cards[Index].Tag := Index;
  Cards[Index].Cursor := crHandPoint; Cards[Index].OnClick := @ToggleCard;
  SetWindowRgn(Cards[Index].Handle,CreateRoundRectRgn(0,0,W,H,ScaleX(22),ScaleY(22)),True);
  CardPaint[Index] := TBitmapImage.Create(WizardForm); CardPaint[Index].Parent := Cards[Index];
  CardPaint[Index].SetBounds(0,0,W,H); CardPaint[Index].Tag := Index;
  CardPaint[Index].Cursor := crHandPoint; CardPaint[Index].OnClick := @ToggleCard;
  CardIcons[Index] := CardLabel(Cards[Index],Icon,ScaleX(22),ScaleY(19),ScaleX(34),ScaleY(34),20,Index,$00F2D177);
  CardIcons[Index].Font.Name := 'Segoe MDL2 Assets';
  CardButtons[Index] := TBitmapButton.Create(WizardForm); CardButtons[Index].Parent := Cards[Index];
  CardButtons[Index].SetBounds(W-ScaleX(132),ScaleY(16),ScaleX(112),ScaleY(32));
  CardButtons[Index].Tag := Index; CardButtons[Index].OnClick := @ToggleCard;
  CardButtons[Index].AutoSize:=False; CardButtons[Index].Cursor:=crHandPoint;
  CardButtons[Index].TabStop:=True;
  CardButtons[Index].Hint := Title+' — Space to choose this setup'; CardButtons[Index].ShowHint := True;
  CardTitles[Index] := CardLabel(Cards[Index],Title,ScaleX(22),ScaleY(64),W-ScaleX(44),ScaleY(32),17,Index,$00EBFADE);
  CardTitles[Index].Font.Name := 'Bahnschrift';
  CardBadges[Index] := CardLabel(Cards[Index],Badge,ScaleX(26),H-ScaleY(41),W-ScaleX(52),ScaleY(24),10,Index,$00B6A184);
  CardBadges[Index].Font.Name := 'Segoe UI Semibold';
  CardDescriptions[Index] := CardLabel(Cards[Index],Description,ScaleX(22),ScaleY(102),W-ScaleX(44),CardBadges[Index].Top-ScaleY(112),12,Index,$00C3B5A3);
  if Compact then begin
    CardIcons[Index].Top:=ScaleY(10); CardIcons[Index].Height:=ScaleY(22); CardIcons[Index].Font.Size:=15;
    CardButtons[Index].Top:=ScaleY(8); CardButtons[Index].Height:=ScaleY(26);
    CardTitles[Index].Font.Size:=13; CardTitles[Index].Top:=ScaleY(40); CardTitles[Index].Height:=ScaleY(24);
    CardBadges[Index].Top:=H-ScaleY(31); CardBadges[Index].Height:=ScaleY(20); CardBadges[Index].Font.Size:=8;
    CardDescriptions[Index].Top:=ScaleY(66); CardDescriptions[Index].Height:=CardBadges[Index].Top-ScaleY(72);
    CardDescriptions[Index].Font.Size:=10;
  end;
  while (CardTitles[Index].Font.Size>11) and not TextFits(CardTitles[Index]) do
    CardTitles[Index].Font.Size:=CardTitles[Index].Font.Size-1;
  while (CardDescriptions[Index].Font.Size>9) and not TextFits(CardDescriptions[Index]) do
    CardDescriptions[Index].Font.Size:=CardDescriptions[Index].Font.Size-1;
  while (CardBadges[Index].Font.Size>8) and not TextFits(CardBadges[Index]) do
    CardBadges[Index].Font.Size:=CardBadges[Index].Font.Size-1;
  if Index=0 then CardBadges[Index].Font.Color := $008DCDEE;
end;

procedure InitializeWizard;
var W,H,X,Y,I: Integer; SourceButton: TNewButton; Compact: Boolean; HeadingLbl,SubLbl: TNewStaticText; AssureY: Integer;
begin
  W:=GetSystemMetrics(0)*88 div 100; H:=GetSystemMetrics(1)*88 div 100;
#ifdef SelectionTestBuild
  W:=StrToIntDef(ExpandConstant('{param:WIDTH|}'),W); H:=StrToIntDef(ExpandConstant('{param:HEIGHT|}'),H);
#endif
  X:=(GetSystemMetrics(0)-W) div 2; Y:=(GetSystemMetrics(1)-H) div 2;
  WizardForm.SetBounds(X,Y,W,H);
  WizardForm.Font.Name:='Segoe UI'; WizardForm.Font.Size:=11;
  ModulesPage:=CreateCustomPage(wpWelcome,'CHOOSE YOUR SETUP','Screen-Free is pre-selected   •   Click Install SynthScan or switch to Complete');
  FeaturePages[0]:=ModulesPage; FeaturePageCount:=1; GridColumns:=2; GridRows:=1;
  Compact := (ModulesPage.SurfaceWidth<ScaleX(1000)) or (ModulesPage.SurfaceHeight<ScaleY(580));
  CardGridTop := 102; NoticeReserve := ScaleY(100);
  if Compact then begin CardGridTop:=74; NoticeReserve:=ScaleY(58); end;

  WizardForm.WizardBitmapImage.Width:=WizardForm.WelcomePage.Width*28 div 100;
  WizardForm.WelcomeLabel1.Left:=WizardForm.WizardBitmapImage.Width+ScaleX(60);
  WizardForm.WelcomeLabel1.Top:=ScaleY(52);
  WizardForm.WelcomeLabel1.Width:=WizardForm.WelcomePage.Width-WizardForm.WelcomeLabel1.Left-ScaleX(55);
  WizardForm.WelcomeLabel1.AutoSize:=False;
  WizardForm.WelcomeLabel1.Font.Name:='Bahnschrift'; WizardForm.WelcomeLabel1.Font.Size:=34;
  WizardForm.WelcomeLabel1.Height:=ScaleY(125);
  WizardForm.WelcomeLabel2.Top:=WizardForm.WelcomeLabel1.Top+ScaleY(150);
  WizardForm.WelcomeLabel2.Left:=WizardForm.WelcomeLabel1.Left;
  WizardForm.WelcomeLabel2.Width:=WizardForm.WelcomeLabel1.Width;
  WizardForm.WelcomeLabel2.AutoSize:=False; WizardForm.WelcomeLabel2.WordWrap:=True;
  WizardForm.WelcomeLabel2.Height:=WizardForm.WelcomePage.Height-WizardForm.WelcomeLabel2.Top-ScaleY(24);
  WizardForm.WelcomeLabel2.Font.Size:=15;
  if Compact then begin
    WizardForm.WelcomeLabel1.Top:=ScaleY(28); WizardForm.WelcomeLabel1.Font.Size:=28; WizardForm.WelcomeLabel1.Height:=ScaleY(104);
    WizardForm.WelcomeLabel2.Top:=WizardForm.WelcomeLabel1.Top+ScaleY(120);
    WizardForm.WelcomeLabel2.Height:=WizardForm.WelcomePage.Height-WizardForm.WelcomeLabel2.Top-ScaleY(20);
    WizardForm.WelcomeLabel2.Font.Size:=12;
    WizardForm.WelcomeLabel2.Caption:='Your HUDs, game text, mining, crafting, Citizens, and mission records together.'+#13#10+#13#10+'Next step: pick Complete (with local Mining OCR) or Screen-Free (zero OCR tools).'+#13#10+#13#10+'Your records stay on this PC.';
  end;
  WizardForm.PageNameLabel.Font.Name:='Bahnschrift'; WizardForm.PageNameLabel.Font.Size:=13;
  WizardForm.PageDescriptionLabel.Font.Size:=11;
  WizardForm.NextButton.Width:=ScaleX(156); WizardForm.NextButton.Height:=ScaleY(36);
  WizardForm.NextButton.Left:=WizardForm.CancelButton.Left-ScaleX(172);
  WizardForm.BackButton.Width:=ScaleX(100); WizardForm.BackButton.Height:=ScaleY(36);
  WizardForm.BackButton.Left:=WizardForm.NextButton.Left-ScaleX(116);
  WizardForm.NextButton.Top:=WizardForm.ClientHeight-ScaleY(52);
  WizardForm.BackButton.Top:=WizardForm.NextButton.Top;
  WizardForm.CancelButton.Top:=WizardForm.NextButton.Top; WizardForm.CancelButton.Height:=ScaleY(36);
  for I:=0 to 2 do begin
    case I of
      0:SourceButton:=WizardForm.BackButton;
      1:SourceButton:=WizardForm.NextButton;
      2:SourceButton:=WizardForm.CancelButton;
    end;
    SourceButton.TabStop:=False;
    NavigationButtons[I]:=TBitmapButton.Create(WizardForm); NavigationButtons[I].Parent:=WizardForm;
    NavigationButtons[I].AutoSize:=False; NavigationButtons[I].Cursor:=crHandPoint;
    NavigationButtons[I].TabStop:=True;
    NavigationButtons[I].SetBounds(SourceButton.Left,SourceButton.Top,SourceButton.Width,SourceButton.Height);
    NavigationButtons[I].Tag:=I; NavigationButtons[I].OnClick:=@NavigationClick;
    NavigationButtons[I].BringToFront;
  end;

  HeadingLbl := TNewStaticText.Create(WizardForm); HeadingLbl.Parent := ModulesPage.Surface;
  HeadingLbl.AutoSize:=False;
  HeadingLbl.SetBounds(0,0,ModulesPage.SurfaceWidth,ScaleY(46));
  HeadingLbl.Caption := 'Install everything, with or without OCR.';
  HeadingLbl.Font.Name := 'Bahnschrift'; HeadingLbl.Font.Size := 26; HeadingLbl.Font.Color := $00F4F0E6;
  if Compact then begin HeadingLbl.Font.Size:=19; HeadingLbl.Height:=ScaleY(30); end;
  Headings[0] := HeadingLbl;

  SubLbl := TNewStaticText.Create(WizardForm); SubLbl.Parent := ModulesPage.Surface;
  SubLbl.AutoSize:=False;
  SubLbl.SetBounds(0,ScaleY(48),ModulesPage.SurfaceWidth,ScaleY(24));
  SubLbl.Caption := 'Click either card to switch. Both options include the full SynthScan companion suite.';
  SubLbl.Font.Size := 11; SubLbl.Font.Color := $00C4B7A0;
  if Compact then begin SubLbl.Top:=ScaleY(32); SubLbl.Height:=ScaleY(18); SubLbl.Font.Size:=9; end;
  Subheadings[0] := SubLbl;

  SelectionLabels[0] := TNewStaticText.Create(WizardForm); SelectionLabels[0].Parent := ModulesPage.Surface;
  SelectionLabels[0].AutoSize:=False;
  SelectionLabels[0].SetBounds(0,ScaleY(76),ModulesPage.SurfaceWidth,ScaleY(20));
  if Compact then begin SelectionLabels[0].Top:=ScaleY(52); SelectionLabels[0].Height:=ScaleY(18); SelectionLabels[0].Font.Size:=9; end
  else SelectionLabels[0].Font.Size := 10;
  SelectionLabels[0].Font.Color := $00BCAA88;

  AddOptionCard(0,'complete','Complete SynthScan (Includes OCR)','Installs every SynthScan tool — HUDs, Citizens, Blueprints, Missions, Hangars, Patch Prep & Mining Tools — plus local Live Mining Recognition for rocks and refineries.','READS GAME WINDOW LOCALLY  /  MINING OCR',#$E890,Compact);
  AddOptionCard(1,'standard','Everything Without OCR (Screen-Free)','Installs every SynthScan tool — HUDs, Citizens, Blueprints, Missions, Hangars, Mining Diary, Piracy & Patch Prep — with zero OCR models or capture components.','NO OCR TOOLS  /  ZERO SCREEN READING',#$E73E,Compact);

  AssureY := ModulesPage.SurfaceHeight - NoticeReserve;
  AssuranceTitles[0] := TLabel.Create(WizardForm); AssuranceTitles[0].Parent := ModulesPage.Surface;
  AssuranceTitles[0].AutoSize:=False; AssuranceTitles[0].Transparent:=True; AssuranceTitles[0].WordWrap:=True;
  AssuranceTitles[0].SetBounds(ScaleX(4),AssureY+ScaleY(4),ModulesPage.SurfaceWidth-ScaleX(8),ScaleY(22));
  AssuranceTitles[0].Caption := 'LOCAL SCREEN READING IS OPTIONAL. YOUR RECORDS STAY ON THIS PC.';
  AssuranceTitles[0].Font.Name := 'Bahnschrift'; AssuranceTitles[0].Font.Size := 13; AssuranceTitles[0].Font.Color := $008DCDEE;
  if Compact then begin AssuranceTitles[0].Font.Size := 10; AssuranceTitles[0].Height := ScaleY(18); end;

  AssuranceBodies[0] := TLabel.Create(WizardForm); AssuranceBodies[0].Parent := ModulesPage.Surface;
  AssuranceBodies[0].AutoSize:=False; AssuranceBodies[0].Transparent:=True; AssuranceBodies[0].WordWrap:=True;
  AssuranceBodies[0].SetBounds(ScaleX(4),AssuranceTitles[0].Top+AssuranceTitles[0].Height+ScaleY(2),ModulesPage.SurfaceWidth-ScaleX(8),NoticeReserve-(AssuranceTitles[0].Height+ScaleY(8)));
  AssuranceBodies[0].Caption := 'Complete mode runs OCR locally on your PC, uploads no screenshots, and pauses when Star Citizen loses focus. Choosing Screen-Free omits all OCR and capture files completely. Saved records remain in AppData.';
  AssuranceBodies[0].Font.Size := 10; AssuranceBodies[0].Font.Color := $00C7BBA7;
  while (AssuranceBodies[0].Font.Size>8) and not TextFits(AssuranceBodies[0]) do
    AssuranceBodies[0].Font.Size := AssuranceBodies[0].Font.Size - 1;

#ifdef ValidationBuild
  WizardForm.WelcomeLabel2.Caption := WizardForm.WelcomeLabel2.Caption+#13#10+#13#10+'ISOLATED TEST: A separate, empty profile. Game-text and permission changes are blocked. Your regular SynthScan records are untouched.';
#endif
  while (WizardForm.WelcomeLabel2.Font.Size>10) and not ContentFits(WizardForm.WelcomeLabel2.Caption,WizardForm.WelcomeLabel2.Font,WizardForm.WelcomeLabel2.Width,WizardForm.WelcomeLabel2.Height) do
    WizardForm.WelcomeLabel2.Font.Size:=WizardForm.WelcomeLabel2.Font.Size-1;
  SelectInstallMode(WizardSilent and (CompareText(ExpandConstant('{param:TYPE|standard}'), 'complete') = 0));
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (PageID=wpSelectComponents) or (PageID=wpSelectTasks);
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID=ModulesPage.ID then begin
    RefreshCards;
    WizardForm.NextButton.Caption:='Install SynthScan';
  end;
  SyncNavigation;
end;
