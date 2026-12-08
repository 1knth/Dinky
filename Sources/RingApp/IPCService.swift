import RingIPC
import RingModel
import RingRender
import RingTrace
import Foundation

// The i3 IPC socket. RingIPC speaks the wire protocol; this answers the requests from the window manager's
// state and sends out its events.

/// What the socket asks of the rest of ring.
protocol IPCResponder: AnyObject {
    /// Runs a command string and returns one result per command, as i3's RUN_COMMAND reply.
    func runCommand(_ text: String) -> [[String: Any]]
    var tree: Tree { get }
    func barConfig(id: String) -> [String: Any]?
    var barIDs: [String] { get }
    var version: [String: Any] { get }
    var bindingModes: [String] { get }
    var bindingMode: String { get }
    /// The reply to GET_CONFIG.
    var configReply: [String: Any] { get }
    /// Pushes every pending change to the screen, for SYNC.
    func flush()
}

final class IPCService {
    let path: String
    private var server: IPCServer?
    private weak var responder: IPCResponder?

    init(path: String) {
        self.path = path
    }

    /// Opens the socket. Throws when the path is taken by another running ring or cannot be created.
    func start(responder: IPCResponder) throws {
        self.responder = responder
        let server = try IPCServer(path: path)
        server.start(queue: .main) { [weak self] type, payload, reply in
            reply(self?.answer(type, payload) ?? Data("{\"success\":false}".utf8))
        }
        self.server = server
    }

    func stop() {
        server?.stop()
        server = nil
    }

    var clientCount: Int { server?.clientCount ?? 0 }

    // MARK: Events

    func send(_ event: IPCEventType, _ payload: [String: Any]) {
        guard let server, server.subscriberCount(for: event) > 0, let data = try? I3JSON.data(payload) else { return }
        server.broadcast(event: event, payload: data)
    }

    /// Whether anyone listens for an event, so that payloads nobody wants are not built.
    func hasSubscribers(for event: IPCEventType) -> Bool {
        (server?.subscriberCount(for: event) ?? 0) > 0
    }

    // MARK: Requests

    private func json(_ value: Any) -> Data {
        (try? I3JSON.data(value)) ?? Data("{\"success\":false}".utf8)
    }

    private func answer(_ type: UInt32, _ payload: Data) -> Data {
        guard let responder else { return json(["success": false]) }
        let text = String(decoding: payload, as: UTF8.self)
        switch IPCMessageType(rawValue: type) {
        case .runCommand:
            Trace.begin("ipc")
            let outcome = responder.runCommand(text)
            Trace.mark("command")
            return json(outcome)
        case .getWorkspaces:
            return json(I3JSON.workspaces(responder.tree))
        case .getOutputs:
            return json(I3JSON.outputs(responder.tree))
        case .getTree:
            return json(I3JSON.tree(responder.tree))
        case .getMarks:
            return json(I3JSON.marks(responder.tree))
        case .getBarConfig:
            if text.isEmpty { return json(responder.barIDs) }
            return json(responder.barConfig(id: text) ?? ["id": NSNull()])
        case .getVersion:
            return json(responder.version)
        case .getBindingModes:
            return json(responder.bindingModes)
        case .getConfig:
            return json(responder.configReply)
        case .sendTick:
            server?.broadcastTick(payload: text)
            return json(["success": true])
        case .sync:
            // i3 answers once its X requests are through. Here that means: everything is on its way to the screen.
            responder.flush()
            return json(["success": true])
        case .getBindingState:
            return json(["name": responder.bindingMode])
        case .subscribe, nil:
            // SUBSCRIBE is the server's own; an unknown type gets what i3 sends for one.
            return json(["success": false, "error": "Unknown message type \(type)"])
        }
    }
}
