{ Writes the free copper of a PcbDoc (tracks, arcs, vias, polygon pours, solid regions and fills that belong
  to no component, keep-outs and the pieces of a poured polygon excepted) as text, for
  Product/hardware/kicad/generator/altium_copper_import.py.

  Run from a command line (Altium Designer must not be running):
    X2.EXE -RScriptingSystem:RunScriptFile(FileName=<this file>|ProcName=Run)

  The caller puts the path of a settings file (key=value: Board, Copper, Log, Done) in place of
  %EXPORT_SETTINGS%. The script writes
  one line per object, lengths in nm from the board origin, angles in degrees:
    T|layer|x1|y1|x2|y2|width|net|locked
    A|layer|centre x|centre y|radius|start angle|end angle|width|net|locked
    V|x|y|size|hole|net|locked
    P|layer|net|pour index|count|segment|...   polygon pour outline
    R|layer|net|hole count|count|x|y|...       solid region, outer contour
    F|layer|net|x1|y1|x2|y2|rotation           fill
  A polygon segment is L,x,y (a vertex) or A,x,y,centre x,centre y,radius,start angle,end angle (an arc,
  counter-clockwise from the start angle).
  Layers are TOP, MID1..MID4, PLANE1..PLANE4 and BOTTOM, the names of the exchange file. }

Var
  Settings : TStringList;
  Log : TStringList;

Procedure L(S : String);
Begin
  Log.Add(S);
  Log.SaveToFile(Settings.Values['Log']);
End;

Function LayerName(Layer : TLayer) : String;
Begin
  If Layer = eTopLayer Then Result := 'TOP'
  Else If Layer = eBottomLayer Then Result := 'BOTTOM'
  Else If Layer = eMidLayer1 Then Result := 'MID1'
  Else If Layer = eMidLayer2 Then Result := 'MID2'
  Else If Layer = eMidLayer3 Then Result := 'MID3'
  Else If Layer = eMidLayer4 Then Result := 'MID4'
  Else If Layer = eInternalPlane1 Then Result := 'PLANE1'
  Else If Layer = eInternalPlane2 Then Result := 'PLANE2'
  Else If Layer = eInternalPlane3 Then Result := 'PLANE3'
  Else If Layer = eInternalPlane4 Then Result := 'PLANE4'
  Else Result := Layer2String(Layer);
End;

Function Nanometres(Value : TCoord) : String;
{ One coordinate unit is 1/10000 mil, 2.54 nm. }
Begin
  Result := IntToStr(Round(Value * 2.54));
End;

Function Degrees(Value : Double) : String;
{ Whole millidegrees, independent of the decimal separator of the locale. }
Begin
  Result := IntToStr(Round(Value * 1000));
End;

Function PolygonLine(Prim : IPCB_Primitive; NetName : String; Ox, Oy : TCoord) : String;
Var
  I : Integer;
  Segment : TPolySegment;
Begin
  Result := 'P|' + LayerName(Prim.Layer) + '|' + NetName + '|' + IntToStr(Prim.PourIndex) + '|' + IntToStr(Prim.PointCount);
  For I := 0 To Prim.PointCount - 1 Do
  Begin
    Segment := Prim.Segments[I];
    If Segment.Kind = ePolySegmentArc Then
      Result := Result + '|A,' + Nanometres(Segment.vx - Ox) + ',' + Nanometres(Segment.vy - Oy) + ','
        + Nanometres(Segment.cx - Ox) + ',' + Nanometres(Segment.cy - Oy) + ',' + Nanometres(Segment.Radius) + ','
        + Degrees(Segment.Angle1) + ',' + Degrees(Segment.Angle2)
    Else
      Result := Result + '|L,' + Nanometres(Segment.vx - Ox) + ',' + Nanometres(Segment.vy - Oy);
  End;
End;

Function RegionLine(Prim : IPCB_Primitive; NetName : String; Ox, Oy : TCoord) : String;
Var
  I : Integer;
  Contour : IPCB_Contour;
Begin
  Contour := Prim.MainContour;
  Result := 'R|' + LayerName(Prim.Layer) + '|' + NetName + '|' + IntToStr(Prim.HoleCount) + '|' + IntToStr(Contour.Count);
  For I := 0 To Contour.Count - 1 Do
    Result := Result + '|' + Nanometres(Contour.x[I] - Ox) + '|' + Nanometres(Contour.y[I] - Oy);
End;

Procedure ExportCopper(Board : IPCB_Board; Path : String);
Var
  Iterator : IPCB_BoardIterator;
  Prim : IPCB_Primitive;
  Lines : TStringList;
  NetName, Locked : String;
  Ox, Oy : TCoord;
Begin
  Ox := Board.XOrigin;
  Oy := Board.YOrigin;
  Lines := TStringList.Create;
  Iterator := Board.BoardIterator_Create;
  Iterator.AddFilter_ObjectSet(MkSet(eTrackObject, eArcObject, eViaObject, ePolyObject, eRegionObject, eFillObject));
  Iterator.AddFilter_LayerSet(AllLayers);
  Iterator.AddFilter_Method(eProcessAll);
  Prim := Iterator.FirstPCBObject;
  While Prim <> Nil Do
  Begin
    If (Not Prim.InComponent) And (Not Prim.IsKeepout) And (Not Prim.InPolygon) Then
    Begin
      If Prim.Net <> Nil Then NetName := Prim.Net.Name Else NetName := '';
      If Prim.Moveable Then Locked := '0' Else Locked := '1';
      If Prim.ObjectId = eTrackObject Then
        Lines.Add('T|' + LayerName(Prim.Layer) + '|' + Nanometres(Prim.X1 - Ox) + '|' + Nanometres(Prim.Y1 - Oy) + '|'
          + Nanometres(Prim.X2 - Ox) + '|' + Nanometres(Prim.Y2 - Oy) + '|' + Nanometres(Prim.Width) + '|' + NetName + '|' + Locked)
      Else If Prim.ObjectId = eArcObject Then
        Lines.Add('A|' + LayerName(Prim.Layer) + '|' + Nanometres(Prim.XCenter - Ox) + '|' + Nanometres(Prim.YCenter - Oy) + '|'
          + Nanometres(Prim.Radius) + '|' + Degrees(Prim.StartAngle) + '|' + Degrees(Prim.EndAngle) + '|' + Nanometres(Prim.LineWidth)
          + '|' + NetName + '|' + Locked)
      Else If Prim.ObjectId = eViaObject Then
        Lines.Add('V|' + Nanometres(Prim.X - Ox) + '|' + Nanometres(Prim.Y - Oy) + '|' + Nanometres(Prim.Size) + '|'
          + Nanometres(Prim.HoleSize) + '|' + NetName + '|' + Locked)
      Else If Prim.ObjectId = ePolyObject Then
        Lines.Add(PolygonLine(Prim, NetName, Ox, Oy))
      Else If (Prim.ObjectId = eRegionObject) And (Prim.Kind = eRegionKind_Copper) Then
        Lines.Add(RegionLine(Prim, NetName, Ox, Oy))
      Else If Prim.ObjectId = eFillObject Then
        Lines.Add('F|' + LayerName(Prim.Layer) + '|' + NetName + '|' + Nanometres(Prim.X1Location - Ox) + '|'
          + Nanometres(Prim.Y1Location - Oy) + '|' + Nanometres(Prim.X2Location - Ox) + '|' + Nanometres(Prim.Y2Location - Oy)
          + '|' + Degrees(Prim.Rotation));
    End;
    Prim := Iterator.NextPCBObject;
  End;
  Board.BoardIterator_Destroy(Iterator);
  Lines.SaveToFile(Path);
  L('copper ' + IntToStr(Lines.Count) + ' objects to ' + Path);
End;

Procedure Run;
Var
  Doc : IServerDocument;
  Board : IPCB_Board;
  Marker : TStringList;
Begin
  Settings := TStringList.Create;
  Settings.LoadFromFile('%EXPORT_SETTINGS%');
  Log := TStringList.Create;
  Try
    Doc := Client.OpenDocument('PCB', Settings.Values['Board']);
    Client.ShowDocument(Doc);
    Board := PCBServer.GetPCBBoardByPath(Settings.Values['Board']);
    If Board = Nil Then Board := PCBServer.GetCurrentPCBBoard;
    If Board = Nil Then L('board not opened: ' + Settings.Values['Board'])
    Else ExportCopper(Board, Settings.Values['Copper']);
  Except
    L('fatal: ' + ExceptionMessage);
  End;
  L('done');
  Marker := TStringList.Create;
  Marker.Add('done');
  Marker.SaveToFile(Settings.Values['Done']);
End;
