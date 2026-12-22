import QtQuick
import QtMultimedia
import QtWebEngine
import QtWebChannel
import QtQuick.Dialogs
import QtQuick.Effects

// La vidéo et son overlay sont dessinés PAR-DESSUS la page web, à l'emplacement que la page réserve.
// (La variante inverse, page transparente au-dessus, laisse des images fantômes avec Qt WebEngine 6.12.)
Window {
    id: win
    width: Math.min(1200, Screen.desktopAvailableWidth * 0.92)
    height: Math.min(850, Screen.desktopAvailableHeight * 0.92)
    minimumWidth: 640; minimumHeight: 520; visible: true
    title: "Local Memories"
    // Sans barre Windows. Les coins sont découpés ici, car seul Windows 11 sait arrondir une fenêtre.
    flags: Qt.Window | Qt.FramelessWindowHint | Qt.WindowSystemMenuHint | Qt.WindowMinMaxButtonsHint
    color: "transparent"
    readonly property bool full: visibility === Window.Maximized || visibility === Window.FullScreen
    function toggleMax() { if (full) showNormal(); else showMaximized() }
    property alias web: web
    property alias player: mp
    property alias output: vo
    property alias stage: stage
    property var sink: vo.videoSink
    property string jsLog: ""
    onClosing: app.shutdown()

    MediaPlayer {
        id: mp
        videoOutput: vo
        audioOutput: AudioOutput { id: audio }
        onPositionChanged: {
            bridge.announceSize()
            bridge.position(bridge.seq, position, duration)
            // son lu mais aucune image décodée (AV1 sur certains PC) : la page demandera une conversion
            if (position > 700 && !bridge.blind && !app.hasFrame()) { bridge.blind = true; bridge.failed(bridge.seq, "image") }
        }
        onPlaybackStateChanged: bridge.playing(bridge.seq, playbackState === MediaPlayer.PlayingState)
        onMediaStatusChanged: if (mediaStatus === MediaPlayer.EndOfMedia) bridge.ended(bridge.seq)
        onErrorOccurred: (e, msg) => bridge.failed(bridge.seq, msg)
    }
    QtObject {
        id: bridge
        WebChannel.id: "bridge"
        property int seq: 0
        signal position(int s, real ms, real total)
        signal playing(int s, bool on)
        signal ended(int s)
        signal failed(int s, string msg)
        signal size(int s, real w, real h)
        signal dropped()

        property size sent: Qt.size(0, 0)
        property bool blind: false
        function announceSize() {  // videoSize tient compte de la rotation, contrairement à sourceRect
            const v = vo.videoSink.videoSize
            if (v.width > 0 && v !== sent) { sent = v; size(seq, v.width, v.height) }
        }
        function load(s, id, muted, converted, preview) {
            mp.stop(); vo.clearOutput()
            seq = s; sent = Qt.size(0, 0); blind = false; audio.muted = muted
            stage.preview = preview; mp.loops = preview ? MediaPlayer.Infinite : 1
            mp.source = app.mediaUrl(id, converted)
            ov.source = app.overlayUrl(id); stage.visible = true
            mp.play()
        }
        function toggleMax() { win.toggleMax() }
        function startMove(x, y) {
            if (win.full) {  // comme Windows : tirer une fenêtre agrandie la détache sous la souris
                const part = x / win.width, gx = win.x + x, gy = win.y + y
                win.showNormal(); win.x = gx - win.width * part; win.y = gy - y
            }
            win.startSystemMove()
        }
        function pickZips() { zipDialog.open() }
        function pickLibrary() { libDialog.open() }
        function pickDestination() { destDialog.open() }
        function unload(s) { if (s === seq) { mp.stop(); mp.source = ""; ov.source = ""; stage.visible = false } }
        function toggle() { if (mp.playbackState === MediaPlayer.PlayingState) mp.pause(); else mp.play() }
        function seek(ms) { mp.position = ms }
        function setVolume(v) { audio.volume = v; audio.muted = v === 0 }
        function place(x, y, w, h, cut) { clipper.y = cut; stage.x = x; stage.y = y - cut; stage.width = w; stage.height = h }
    }
    WebChannel { id: channel; registeredObjects: [bridge]; Component.onCompleted: registerObject("app", app) }
    FileDialog {
        id: zipDialog
        title: "Choisis les ZIP de ton export Snapchat"
        fileMode: FileDialog.OpenFiles
        nameFilters: ["Fichiers ZIP (*.zip)"]
        onAccepted: app.addPaths(selectedFiles.map(u => u.toString()))
    }
    FolderDialog { id: libDialog; title: "Dossier contenant tes souvenirs"; onAccepted: app.openFolder(selectedFolder.toString()) }
    FolderDialog { id: destDialog; title: "Où ranger tes souvenirs ?"; onAccepted: app.setDestination(selectedFolder.toString()) }
    Item {
        id: frame
        anchors.fill: parent
        layer.enabled: !win.full
        layer.effect: MultiEffect { maskEnabled: true; maskSource: shape; maskThresholdMin: 0.5; maskSpreadAtMin: 1 }
        Rectangle { anchors.fill: parent; color: "#0e0e10" }
        WebEngineView {
            id: web
            anchors.fill: parent
            backgroundColor: "#0e0e10"
            webChannel: channel
            url: startUrl
            profile: WebEngineProfile { offTheRecord: true }
            onContextMenuRequested: request => request.accepted = true  // pas de menu « Actualiser / Source »
            onNavigationRequested: request => { if (!request.url.toString().startsWith(startUrl)) request.reject() }
            onLoadingChanged: info => { if (info.status === WebEngineView.LoadStartedStatus) bridge.unload(bridge.seq) }
            onJavaScriptConsoleMessage: (level, msg, line, src) => { win.jsLog += msg + "\n"; console.log("JS:", msg, line) }
        }
        Item {  // coupe l'aperçu au survol sous l'en-tête, que la page garde visible en défilant
            id: clipper
            width: parent.width; height: parent.height - y
            clip: true
            Rectangle { id: stageShape; width: stage.width; height: stage.height; radius: 8; visible: false; layer.enabled: stage.preview }
            Item {  // sans zone cliquable : la souris traverse et reste gérée par la page
                id: stage
                visible: false
                property bool preview: false  // aperçu au survol : remplit la vignette, coins arrondis
                layer.enabled: preview
                layer.effect: MultiEffect { maskEnabled: true; maskSource: stageShape; maskThresholdMin: 0.5; maskSpreadAtMin: 1 }
                VideoOutput {
                    id: vo
                    anchors.fill: parent
                    fillMode: stage.preview ? VideoOutput.PreserveAspectCrop : VideoOutput.PreserveAspectFit
                    endOfStreamPolicy: VideoOutput.KeepLastFrame
                }
                Image { id: ov; anchors.fill: parent; fillMode: stage.preview ? Image.PreserveAspectCrop : Image.Stretch; asynchronous: true; mipmap: true }
            }
        }
        DropArea {
            id: drop
            anchors.fill: parent
            keys: ["text/uri-list"]
            onDropped: d => { d.acceptProposedAction(); app.addPaths(Array.from(d.urls).map(u => u.toString())); bridge.dropped() }
            Rectangle {
                anchors.fill: parent; anchors.margins: 12; radius: 18
                visible: drop.containsDrag
                color: "#e0101014"; border.color: "#fffc00"; border.width: 3
                Text { anchors.centerIn: parent; text: "Dépose tes ZIP ici"; color: "#fffc00"; font.pixelSize: 34; font.bold: true }
            }
        }
        Row {
            anchors { top: parent.top; right: parent.right; topMargin: 8; rightMargin: 8 }
            WinButton { glyph: "\uE921"; tip: "Réduire"; onClicked: win.showMinimized() }
            WinButton { glyph: win.full ? "\uE923" : "\uE922"; tip: win.full ? "Restaurer" : "Agrandir"; onClicked: win.toggleMax() }
            WinButton { glyph: "\uE8BB"; tip: "Fermer"; hot: "#c42b1c"; onClicked: win.close() }
        }
    }
    Rectangle { id: shape; anchors.fill: parent; radius: 12; visible: false; layer.enabled: true }
    Rectangle { anchors.fill: parent; radius: 12; color: "transparent"; border.color: "#34343b"; visible: !win.full }

    component WinButton: Rectangle {
        id: wb
        property string glyph
        property string tip
        property color hot: "#2a2a30"
        signal clicked()
        width: 42; height: 34; radius: 8
        color: ma.containsMouse ? hot : "transparent"
        Accessible.role: Accessible.Button
        Accessible.name: tip
        Text { anchors.centerIn: parent; text: wb.glyph; color: "#e8e8ea"; font { family: "Segoe MDL2 Assets"; pixelSize: 10 } }
        MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; onClicked: wb.clicked() }
    }
    component Edge: MouseArea {  // bords invisibles pour redimensionner
        property int edges
        enabled: !win.full; visible: enabled
        onPressed: win.startSystemResize(edges)
    }
    Edge { edges: Qt.LeftEdge; width: 5; anchors { left: parent.left; top: parent.top; bottom: parent.bottom } cursorShape: Qt.SizeHorCursor }
    Edge { edges: Qt.RightEdge; width: 5; anchors { right: parent.right; top: parent.top; bottom: parent.bottom } cursorShape: Qt.SizeHorCursor }
    Edge { edges: Qt.TopEdge; height: 5; anchors { top: parent.top; left: parent.left; right: parent.right } cursorShape: Qt.SizeVerCursor }
    Edge { edges: Qt.BottomEdge; height: 5; anchors { bottom: parent.bottom; left: parent.left; right: parent.right } cursorShape: Qt.SizeVerCursor }
    Edge { edges: Qt.TopEdge | Qt.LeftEdge; width: 12; height: 12; anchors { top: parent.top; left: parent.left } cursorShape: Qt.SizeFDiagCursor }
    Edge { edges: Qt.TopEdge | Qt.RightEdge; width: 12; height: 12; anchors { top: parent.top; right: parent.right } cursorShape: Qt.SizeBDiagCursor }
    Edge { edges: Qt.BottomEdge | Qt.LeftEdge; width: 12; height: 12; anchors { bottom: parent.bottom; left: parent.left } cursorShape: Qt.SizeBDiagCursor }
    Edge { edges: Qt.BottomEdge | Qt.RightEdge; width: 12; height: 12; anchors { bottom: parent.bottom; right: parent.right } cursorShape: Qt.SizeFDiagCursor }
}
