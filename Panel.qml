import QtQuick
import QtQuick.Layouts
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Panel {
  id: root
  moduleName: "meliani.ntfy"
  ipcTarget: "meliani.ntfy"
  manageIpc: false

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  readonly property color foreground: bar ? bar.foreground : Commons.Color.foreground
  readonly property color dim: Qt.darker(foreground, 1.5)
  readonly property string fontFamily: bar ? bar.fontFamily : Style.font.family
  readonly property string script: decodeURIComponent(String(Qt.resolvedUrl("ntfyctl.py")).replace(/^file:\/\//, ""))

  // Last status printed by ntfyctl.py.
  property var info: ({ host: "", service: "unknown", topics: [], error: "" })
  property bool busy: false
  readonly property bool running: info.service === "active"
  readonly property bool missing: info.service === "missing"
  readonly property int enabledCount: (info.topics || []).filter(function(t) { return t.enabled }).length

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  function run(args) {
    busy = true
    runner.createObject(root, { command: ["python3", "-I", script].concat(args) })
  }

  Component {
    id: runner
    Process {
      running: true
      stdout: StdioCollector {
        onStreamFinished: {
          try { root.info = JSON.parse(text) } catch (e) { root.info = Object.assign({}, root.info, { error: "ntfyctl: " + String(text).slice(0, 200) }) }
          root.busy = false
        }
      }
      onExited: destroy()
    }
  }

  onOpenedChanged: if (opened) run(["status"])
  Component.onCompleted: run(["status"])

  // The bar icon follows the subscriber; one cheap check every two minutes.
  Timer { interval: 120000; repeat: true; running: true; onTriggered: if (!root.busy) root.run(["status"]) }

  ShellIpc {
    target: root.ipcTarget
    function open(): void { root.open() }
    function close(): void { root.close() }
    function toggle(): void { root.toggle() }
    function state(): string { return JSON.stringify(root.info) }
  }

  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.running ? "\u{F1A29}" : "\u{F00A0}"
    opacity: root.running ? 1 : 0.55
    tooltipText: root.missing ? strings.t("notInstalled")
      : root.running ? strings.tn("tooltip.listening", root.enabledCount).arg(Commons.I18n.formatNumber(root.enabledCount))
      : strings.t("tooltip.paused")
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.RightButton && !root.missing) root.run([root.running ? "pause" : "resume"])
      else root.toggle()
    }
  }

  KeyboardPanel {
    id: panel
    anchorItem: button
    owner: root
    bar: root.bar
    open: root.opened
    focusTarget: panel.loadedContent
    contentWidth: panel.fittedContentWidth(Style.space(380))
    contentHeight: panel.fittedContentHeight(panel.loadedContent ? panel.loadedContent.implicitHeight : Style.space(240))
    heightLive: true

    content: PanelKeyCatcher {
      id: keys
      anchors.fill: parent
      implicitHeight: column.implicitHeight
      onCloseRequested: root.close()
      onTabRequested: function(direction) { root.switchPanel(direction) }
      onTextKey: function(text) { addField.forceActiveFocus(); addField.insert(addField.cursorPosition, text) }

      ColumnLayout {
        id: column
        width: parent.width
        spacing: Style.space(8)

        RowLayout {
          Layout.fillWidth: true
          spacing: Style.space(8)
          Text {
            textFormat: Text.PlainText
            text: "ntfy"
            color: root.foreground
            font.family: root.fontFamily
            font.pixelSize: Style.font.subtitle
            font.bold: true
          }
          Text {
            Layout.fillWidth: true
            textFormat: Text.PlainText
            elide: Text.ElideRight
            text: root.missing ? strings.t("notInstalled") : (root.info.host || "") + " · " + strings.t(root.running ? "listening" : "paused")
            color: root.dim
            font.family: root.fontFamily
            font.pixelSize: Style.font.caption
          }
          ToggleSwitch {
            visible: !root.missing
            checked: root.running
            busy: root.busy
            onToggled: root.run([root.running ? "pause" : "resume"])
          }
          Button {
            visible: root.missing
            text: strings.t("install")
            onClicked: root.run(["setup"])
          }
        }

        PanelSectionHeader {
          Layout.fillWidth: true
          text: strings.t("topics")
          foreground: root.foreground
          fontFamily: root.fontFamily
        }

        Text {
          visible: (root.info.topics || []).length === 0
          textFormat: Text.PlainText
          text: strings.t("noTopics")
          color: root.dim
          font.family: root.fontFamily
          font.pixelSize: Style.font.body
        }

        Repeater {
          model: root.info.topics || []
          delegate: RowLayout {
            required property var modelData
            Layout.fillWidth: true
            spacing: Style.space(6)

            ToggleSwitch {
              checked: modelData.enabled
              busy: root.busy
              onToggled: root.run([modelData.enabled ? "disable" : "enable", modelData.topic])
            }
            ColumnLayout {
              Layout.fillWidth: true
              spacing: 0
              Text {
                Layout.fillWidth: true
                textFormat: Text.PlainText
                elide: Text.ElideMiddle
                text: modelData.name
                color: modelData.enabled ? root.foreground : root.dim
                font.family: root.fontFamily
                font.pixelSize: Style.font.body
              }
              Text {
                visible: modelData.host !== root.info.host
                textFormat: Text.PlainText
                text: modelData.host
                color: root.dim
                font.family: root.fontFamily
                font.pixelSize: Style.font.caption
              }
            }
            PanelActionButton {
              iconText: "\u{F048A}"
              tooltipText: strings.t("test")
              foreground: root.foreground
              fontFamily: root.fontFamily
              onClicked: root.run(["test", modelData.topic, strings.t("testTitle"), strings.t("testMessage")])
            }
            PanelActionButton {
              iconText: "\u{F0A7A}"
              tooltipText: strings.t("remove")
              foreground: root.foreground
              fontFamily: root.fontFamily
              onClicked: root.run(["remove", modelData.topic])
            }
          }
        }

        TextField {
          id: addField
          Layout.fillWidth: true
          placeholderText: strings.t("addPlaceholder")
          onAccepted: {
            var topic = text.trim()
            if (topic !== "") { root.run(["add", topic]); text = "" }
          }
        }

        Text {
          visible: (root.info.error || "") !== ""
          Layout.fillWidth: true
          textFormat: Text.PlainText
          wrapMode: Text.Wrap
          text: root.info.error || ""
          color: Commons.Color.urgent || root.foreground
          font.family: root.fontFamily
          font.pixelSize: Style.font.caption
        }
      }
    }
  }
}
