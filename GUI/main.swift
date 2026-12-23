import AppKit
import WebKit

let resources = Bundle.main.resourceURL!
let name = Bundle.main.object(forInfoDictionaryKey:"CFBundleName") as! String
let testing = CommandLine.arguments.dropFirst().first == "--ui-test"
let app = NSApplication.shared
let window = NSWindow(contentRect: NSRect(x:0,y:0,width:1080,height:756),
                      styleMask:[.titled,.closable,.resizable,.miniaturizable],backing:.buffered,defer:false)
let config = WKWebViewConfiguration()
config.websiteDataStore = .nonPersistent()
let view = WKWebView(frame:window.contentView!.bounds,configuration:config)
typealias Payload = [String:Any]
typealias Reply = (Any?, String?) -> Void

func folderForData() throws -> URL {
    if testing { return FileManager.default.temporaryDirectory.appendingPathComponent("test-\(getpid())") }
    return try FileManager.default.url(for:.applicationSupportDirectory,in:.userDomainMask,
                                      appropriateFor:nil,create:true).appendingPathComponent(name)
}

func backend(_ input:Payload) throws -> Payload {
    var payload = input
    payload["test"] = testing
    payload["dataDir"] = try folderForData().path
    guard let python = ["/opt/homebrew/bin/python3","/usr/local/bin/python3","/usr/bin/python3"].first(where: FileManager.default.isExecutableFile) else {
        return ["error":"Для этой операции нужен Python 3."]
    }
    let task = Process(), output = Pipe(), source = Pipe()
    task.executableURL = URL(fileURLWithPath:python)
    task.arguments = ["-I","-B",resources.appendingPathComponent("bridge.py").path]
    task.currentDirectoryURL = resources
    task.standardInput = source
    task.standardOutput = output
    task.standardError = FileHandle.nullDevice
    let bytes = try JSONSerialization.data(withJSONObject:payload)
    try task.run()
    try source.fileHandleForWriting.write(contentsOf:bytes)
    try source.fileHandleForWriting.close()
    let result = output.fileHandleForReading.readDataToEndOfFile()
    task.waitUntilExit()
    guard let value = try? JSONSerialization.jsonObject(with:result) as? Payload else {
        return ["error":"Не удалось выполнить операцию. Проверьте формат данных и доступность Python."]
    }
    return value
}

class Controller:NSObject, NSApplicationDelegate, WKNavigationDelegate, WKScriptMessageHandlerWithReply {
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication) -> Bool { true }
    func userContentController(_ controller:WKUserContentController, didReceive msg:WKScriptMessage, replyHandler reply:@escaping Reply) {
        guard msg.frameInfo.isMainFrame, let data=msg.body as? Payload, let action=data["action"] as? String else {
            reply(nil,"Недоступно"); return
        }
        let text = data["text"] as? String ?? ""
        switch action {
        case "file","folder","read","application":
            let panel = NSOpenPanel()
            panel.canChooseDirectories = action == "folder"
            panel.canChooseFiles = !panel.canChooseDirectories
            panel.allowsMultipleSelection = false
            panel.prompt = action == "folder" ? "Выбрать папку" : "Открыть"
            panel.title = name
            if action == "application" { panel.directoryURL=URL(fileURLWithPath:"/Applications") }
            guard panel.runModal() == .OK, let url=panel.url else {reply(nil,nil);return}
            do {
                if action == "read" {
                    let info=try url.resourceValues(forKeys:[.fileSizeKey,.isRegularFileKey])
                    guard info.isRegularFile == true, (info.fileSize ?? 0) <= 16*1024*1024 else {
                        reply(nil,"Выберите обычный файл до 16 МиБ.");return
                    }
                    reply(try String(contentsOf:url,encoding:.utf8),nil)
                }
                else if action == "application" { reply(Bundle(url:url)?.bundleIdentifier,nil) }
                else {reply(url.path,nil)}
            } catch { reply(nil,"Нужен текстовый файл UTF-8.") }
        case "save":
            let panel=NSSavePanel()
            panel.isExtensionHidden=false
            panel.nameFieldStringValue=data["filename"] as? String ?? "result.txt"
            guard panel.runModal() == .OK, let url=panel.url else {reply(false,nil);return}
            do { try text.write(to:url,atomically:true,encoding:.utf8); reply(url.lastPathComponent,nil) }
            catch {reply(nil,error.localizedDescription)}
        case "copy":
            NSPasteboard.general.clearContents()
            reply(NSPasteboard.general.setString(text,forType:.string),nil)
        case "show":
            guard FileManager.default.fileExists(atPath:text) else {reply(nil,"Файл перемещён или удалён.");return}
            NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath:text)])
            reply(true,nil)
        // native actions
        default:
            DispatchQueue.global(qos:.userInitiated).async {
                do {
                    let result=try backend(data)
                    DispatchQueue.main.async { reply(result["value"],result["error"] as? String) }
                } catch {
                    let reason=error.localizedDescription
                    DispatchQueue.main.async {reply(nil,reason)}
                }
            }
        }
    }
    func webView(_ webView:WKWebView, decidePolicyFor nav:WKNavigationAction,decisionHandler:@escaping(WKNavigationActionPolicy)->Void) {
        decisionHandler(nav.request.url?.scheme == "about" ? .allow : .cancel)
    }
    func webView(_ webView:WKWebView, didFinish navigation:WKNavigation!) {
        guard testing else {return}
        let script = try! String(contentsOf:resources.appendingPathComponent("test.js"),encoding:.utf8)
        webView.callAsyncJavaScript(script, arguments:[:], in:nil, in:.page) { result in
            switch result {
            case .failure(let e): print(e as NSError); exit(1)
            case .success(let value):
                print(name, value)
                guard let out = ProcessInfo.processInfo.environment["UI_PREVIEW"] else { exit(0) }
                webView.takeSnapshot(with:nil) { image,_ in
                    guard let tiff=image?.tiffRepresentation,
                          let png=NSBitmapImageRep(data:tiff)?.representation(using:.png,properties:[:])
                    else {exit(1)}
                    try! png.write(to:URL(fileURLWithPath:out))
                    exit(0)
                }
            }
        }
    }
}
let controller=Controller()
app.delegate=controller
app.setActivationPolicy(.regular)
let menu=NSMenu()
let main=menu.addItem(withTitle:name,action:nil,keyEquivalent:"")
main.submenu=NSMenu()
main.submenu!.addItem(withTitle:"Завершить "+name,action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
main.submenu!.insertItem(withTitle:"Закрыть окно",action:#selector(NSWindow.performClose(_:)),keyEquivalent:"w",at:0)
let edit=menu.addItem(withTitle:"Правка",action:nil,keyEquivalent:"")
edit.submenu=NSMenu(title:"Правка")
for (title,action,key) in [("Отменить","undo:","z"),("Вырезать","cut:","x"),("Копировать","copy:","c"),("Вставить","paste:","v"),("Выделить всё","selectAll:","a")] {
    edit.submenu!.addItem(withTitle:title,action:Selector((action)),keyEquivalent:key)
}
app.mainMenu=menu
window.title=name
window.contentMinSize=NSSize(width:760,height:560)
window.contentView=view
window.center()
view.navigationDelegate=controller
if !testing { window.setFrameAutosaveName(name+" Main Window") }
view.configuration.userContentController.addScriptMessageHandler(controller,contentWorld:.page,name:"host")
let source=try String(contentsOf:resources.appendingPathComponent("index.html"),encoding:.utf8)
view.loadHTMLString(source,baseURL:nil)
if testing {
    window.orderBack(nil)
    DispatchQueue.main.asyncAfter(deadline:.now()+40){ print("UI timeout");exit(1) }
} else {
    window.makeKeyAndOrderFront(nil)
    app.activate(ignoringOtherApps:true)
}
app.run()
