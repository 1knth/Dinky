import AppKit
import RingPolicy
import RingPrivate

// WindowServer through RingPrivate. Everything here is a WindowServer call: none of it waits on an app.

final class SkyLightServer: WindowServer {
    var onEvent: ((ServerEvent) -> Void)?
    let capabilities: ServerCapabilities
    private let scheduler: Scheduler
    /// Full-screen Spaces as of the last look at the displays.
    private var fullscreenSpaces: Set<UInt64> = []

    init(scheduler: Scheduler) {
        self.scheduler = scheduler
        let found = rn_capabilities()
        capabilities = ServerCapabilities(moveToSpace: found.spaces && found.bridgedMove,
                                          createSpace: found.spaces && found.spaceCreate,
                                          destroySpace: found.spaces && found.spaceDestroy,
                                          focus: found.focus, stages: found.stages)
    }

    /// Starts WindowServer notifications. False when none could be registered.
    func start() -> Bool {
        let context = Unmanaged.passUnretained(self).toOpaque()
        let status = rn_events_start({ event, context in
            guard let context else { return }
            Unmanaged<SkyLightServer>.fromOpaque(context).takeUnretainedValue().handle(event.pointee)
        }, context)
        return status == .success
    }

    func stop() {
        rn_events_stop()
    }

    private func handle(_ event: RNEvent) {
        switch event.kind {
        case .windowCreate, .windowDestroy, .windowClose, .windowHide, .windowUnhide, .windowReorder, .windowLevel:
            onEvent?(.windowsChanged)
        case .windowMove, .windowResize:
            onEvent?(.frameChanged(event.windowID))
        case .spaceCreated, .spaceDestroyed:
            // Mission Control makes a Space of its own for as long as it is open, and there is no other word
            // from WindowServer that it opened or closed.
            onEvent?(.missionControlChanged)
            onEvent?(.spacesChanged)
        case .spaceChange:
            onEvent?(.spacesChanged)
        case .frontAppChange:
            onEvent?(.frontAppChanged)
        case .missionControlEnter:
            onEvent?(.missionControlChanged)
        default:
            break
        }
    }

    var isMissionControlShowing: Bool { rn_mission_control_is_showing() }

    // MARK: Displays and Spaces

    func displaySpaces() -> [DisplaySpaces]? {
        var list = RNDisplayList()
        guard rn_copy_displays(&list) == .success else { return nil }
        defer { rn_display_list_free(&list) }
        let displays = UnsafeBufferPointer(start: list.displays, count: list.count).map { display -> DisplaySpaces in
            let spaces = UnsafeBufferPointer(start: display.spaces, count: display.spaceCount).map { space -> SpaceEntry in
                let kind: SpaceKind = space.type == .user ? .user : space.type == .fullscreen ? .fullscreen : .system
                return SpaceEntry(id: space.spaceID, kind: kind)
            }
            return DisplaySpaces(display: String(cString: display.identifier), uuid: String(cString: display.uuid),
                                 shown: display.currentSpaceID, spaces: spaces)
        }
        fullscreenSpaces = Set(displays.flatMap(\.spaces).filter { $0.kind == .fullscreen }.map(\.id))
        return displays
    }

    func spaceExists(_ space: UInt64) -> Bool {
        // An id that is no Space, or no longer one, has no type.
        rn_space_type(space) != .unknown
    }

    func move(_ windows: [UInt32], toSpace space: UInt64) -> Bool {
        guard capabilities.moveToSpace, !windows.isEmpty else { return false }
        return rn_move_windows_to_space(windows, windows.count, space) == .success
    }

    func createSpace(forDisplay key: String) -> UInt64? {
        guard capabilities.createSpace else { return nil }
        var status = RNStatus.failed
        let space = rn_create_space(key, &status)
        if space == 0 { Log.warn("could not create a Space on display \(key): status \(status.rawValue)") }
        return space == 0 ? nil : space
    }

    func destroySpace(_ space: UInt64) -> Bool {
        guard capabilities.destroySpace else { return false }
        var status = rn_destroy_space(space)
        // A display's current Space is not removed. On the way out the display was asked to leave it a moment
        // ago, and WindowServer takes a few milliseconds over that.
        var waited = 0
        while status == .invalidArgument, waited < 100, rn_space_type(space) == .user {
            usleep(2000)
            waited += 1
            status = rn_destroy_space(space)
        }
        return status == .success
    }

    func setStage(_ space: UInt64, away: Bool) {
        let offset = away ? StageGeometry.away : .zero
        let status = rn_space_set_offset(space, offset.x, offset.y)
        if status != .success { Log.debug("sliding Space \(space) failed: status \(status.rawValue)") }
    }

    func show(_ spaces: [UInt64]) {
        guard !spaces.isEmpty else { return }
        let status = rn_show_spaces(spaces, spaces.count)
        if status != .success { Log.debug("showing Spaces \(spaces) failed: status \(status.rawValue)") }
    }

    func hide(_ spaces: [UInt64]) {
        guard !spaces.isEmpty else { return }
        let status = rn_hide_spaces(spaces, spaces.count)
        if status != .success { Log.debug("hiding Spaces \(spaces) failed: status \(status.rawValue)") }
    }

    func setFrontApp(_ pid: Int32, ofSpace space: UInt64) {
        let status = rn_space_set_front_process(space, pid)
        if status != .success { Log.debug("making \(pid) the front app of Space \(space) failed: status \(status.rawValue)") }
    }

    func setCurrentSpace(_ space: UInt64, forDisplay key: String) {
        let status = rn_display_set_current_space(key, space)
        if status != .success { Log.debug("making Space \(space) current on \(key) failed: status \(status.rawValue)") }
    }

    // MARK: Windows

    private func facts(_ info: RNWindowInfo) -> ServerFacts {
        ServerFacts(exists: info.exists, pid: info.pid, level: Int(info.level), parentID: info.parentID,
                    isDocument: info.isDocument, isVisible: info.isVisible, isMinimized: info.isMinimized,
                    isAppHidden: info.isAppHidden, spaceID: info.spaceID,
                    isOnFullscreenSpace: fullscreenSpaces.contains(info.spaceID),
                    // A window on a Space that is slid away is reported moved by the slide.
                    frame: StageGeometry.actual(info.frame))
    }

    func windows(known: Set<UInt32>) -> [UInt32: ServerFacts]? {
        var list = RNWindowIDList()
        var ids = known
        if rn_copy_all_space_windows(0, [.minimized, .appHidden, .orderedOut], &list) == .success {
            ids.formUnion(UnsafeBufferPointer(start: list.ids, count: list.count))
            rn_window_id_list_free(&list)
        }
        guard !ids.isEmpty else { return [:] }
        let ordered = Array(ids)
        var infos = [RNWindowInfo](repeating: RNWindowInfo(), count: ordered.count)
        // No answer is not "no windows": the caller keeps what it knows and looks again.
        guard rn_copy_window_infos(ordered, ordered.count, &infos) == .success else { return nil }
        var result: [UInt32: ServerFacts] = [:]
        result.reserveCapacity(ordered.count)
        for (id, info) in zip(ordered, infos) where info.exists { result[id] = facts(info) }
        return result
    }

    func facts(_ window: UInt32) -> ServerFacts? {
        let info = rn_window_info(window)
        return info.exists ? facts(info) : nil
    }

    func watch(_ windows: Set<UInt32>) {
        let ids = Array(windows)
        _ = rn_events_watch_windows(ids, ids.count)
    }

    func cornerRadius(_ window: UInt32) -> CGFloat {
        CGFloat(rn_window_info(window).cornerRadius)
    }

    func window(at point: CGPoint) -> UInt32? {
        let found = rn_window_at_point(point, rn_main_connection(), nil)
        return found == 0 ? nil : found
    }

    // MARK: Focus and the pointer

    func frontPID() -> Int32 { rn_front_process() }

    func focus(_ window: UInt32, pid: Int32, raise: Bool, previous: UInt32?) {
        guard capabilities.focus else {
            // Without the private calls the app is activated the public way, which brings its windows forward;
            // the caller raises the window through Accessibility so that it is the one in front.
            NSRunningApplication(processIdentifier: pid)?.activate(options: [])
            return
        }
        let status = raise ? rn_focus_window(pid, window) : rn_focus_window_without_raise(pid, window, previous ?? 0)
        if status != .success { Log.debug("focus \(window) of \(pid) failed: status \(status.rawValue)") }
    }

    private var finder: NSRunningApplication? {
        NSRunningApplication.runningApplications(withBundleIdentifier: "com.apple.finder").first
    }

    func desktopPID() -> Int32 { finder?.processIdentifier ?? 0 }

    /// The Finder draws each screen's desktop in a window of its own, at the desktop icon level. Making that
    /// window key puts the Finder in front with the desktop focused and none of its windows key (measured on
    /// macOS 15.7.7: the Finder's focused window is then the desktop's scroll area). Fronting the Finder without
    /// naming a window is not enough: it makes the Finder's last window key, wherever that window is.
    func focusDesktop(ofScreen frame: CGRect) {
        guard let finder else { return }
        let pid = finder.processIdentifier
        let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]] ?? []
        let level = Int(CGWindowLevelForKey(.desktopIconWindow))
        let desktops = list.compactMap { entry -> (id: UInt32, bounds: CGRect)? in
            guard (entry[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == pid,
                  (entry[kCGWindowLayer as String] as? NSNumber)?.intValue == level,
                  let id = (entry[kCGWindowNumber as String] as? NSNumber)?.uint32Value,
                  let dictionary = entry[kCGWindowBounds as String] as? NSDictionary,
                  let bounds = CGRect(dictionaryRepresentation: dictionary as CFDictionary) else { return nil }
            return (id, bounds)
        }
        // The desktop window of the screen asked for, else any.
        let center = CGPoint(x: frame.midX, y: frame.midY)
        guard let desktop = desktops.first(where: { $0.bounds.contains(center) }) ?? desktops.first else { return }
        let status = rn_focus_window_without_raise(pid, desktop.id, 0)
        if status != .success { Log.debug("focusing the desktop failed: status \(status.rawValue)") }
    }

    var cursor: CGPoint { rn_cursor_location() }
    func warpCursor(to point: CGPoint) { _ = rn_warp_cursor(point) }
    var isLeftMouseDown: Bool { CGEventSource.buttonState(.combinedSessionState, button: .left) }
}
