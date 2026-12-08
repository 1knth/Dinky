// Focus and the pointer. The focus calls are the SkyLight half of focusing a window (yabai's
// window_manager_focus_window_with_raise / _without_raise); the Accessibility raise, where wanted, is done
// by the caller. They post to WindowServer and return without waiting for the app.
#pragma once

#include "RNCore.h"

CF_EXTERN_C_BEGIN
CF_ASSUME_NONNULL_BEGIN

/// The front process (_SLPSGetFrontProcess); 0 if unknown.
pid_t rn_front_process(void);

/// Makes the window's app the front process with the window on top and makes the window key:
/// _SLPSSetFrontProcessWithOptions(psn, window, 0x200) and the two key-window event records. Raise the window
/// with Accessibility (kAXRaiseAction) as well to bring it above the app's other windows.
RNStatus rn_focus_window(pid_t pid, uint32_t windowID);

/// Makes the window key without changing the stacking order: _SLPSSetFrontProcessWithOptions(psn, window,
/// 0x400) and the two key-window event records. When the window's app is already the front process, pass its
/// current key window as `previousKeyWindowID` (0 if none or unknown): it is told it lost key first, then the
/// target that it gained it, 10 ms apart, which some apps need (yabai). Blocks the calling thread for those
/// 10 ms in that case only.
RNStatus rn_focus_window_without_raise(pid_t pid, uint32_t windowID, uint32_t previousKeyWindowID);

/// The pointer location in global top-left coordinates.
CGPoint rn_cursor_location(void);

/// Moves the pointer without posting a mouse event, and reattaches the mouse at once so real movement is not
/// held back for the usual quarter second after a warp.
RNStatus rn_warp_cursor(CGPoint point);

CF_ASSUME_NONNULL_END
CF_EXTERN_C_END
