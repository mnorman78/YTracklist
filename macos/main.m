// YTracklist's Mac window. Starts the bundled Python server on a free local port
// and shows its page. The server exits when this app does.
#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>

@interface AppDelegate : NSObject <NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate>
@end

@implementation AppDelegate {
    NSWindow *_window;
    WKWebView *_web;
    NSTask *_server;
    NSPipe *_serverInput;  // closes when the app ends, even in a crash
    NSURL *_home;
    BOOL _quitting;
}

- (void)applicationDidFinishLaunching:(NSNotification *)note {
    NSApp.mainMenu = [self makeMenu];
    _web = [[WKWebView alloc] initWithFrame:NSZeroRect];
    _web.navigationDelegate = self;
    _web.UIDelegate = self;
    _web.underPageBackgroundColor = NSColor.windowBackgroundColor;
    _window = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 940, 760)
                                          styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable |
                                                    NSWindowStyleMaskMiniaturizable | NSWindowStyleMaskResizable
                                            backing:NSBackingStoreBuffered
                                              defer:NO];
    _window.title = @"YTracklist";
    _window.releasedWhenClosed = NO;
    _window.contentMinSize = NSMakeSize(420, 480);
    _window.contentView = _web;
    [_window center];
    [_window setFrameAutosaveName:@"Main"];
    [_window makeKeyAndOrderFront:nil];
    [NSApp activateIgnoringOtherApps:YES];
    [self startServer];
}

- (void)startServer {
    __weak AppDelegate *weakSelf = self;
    _server = [NSTask new];
    _serverInput = [NSPipe pipe];
    NSPipe *output = [NSPipe pipe];
    _server.executableURL = [NSBundle.mainBundle.resourceURL URLByAppendingPathComponent:@"server/server"];
    _server.arguments = @[ @"--app" ];
    _server.standardInput = _serverInput;
    _server.standardOutput = output;
    _server.terminationHandler = ^(NSTask *task) {
        dispatch_async(dispatch_get_main_queue(), ^{
            [weakSelf stopped:@"Its background service stopped. Open YTracklist again."];
        });
    };
    // The server's first line of output is its address.
    NSMutableData *received = [NSMutableData data];
    output.fileHandleForReading.readabilityHandler = ^(NSFileHandle *handle) {
        NSData *data = handle.availableData;
        if (!data.length) { handle.readabilityHandler = nil; return; }
        [received appendData:data];
        NSString *text = [[NSString alloc] initWithData:received encoding:NSUTF8StringEncoding];
        NSRange end = [text rangeOfString:@"\n"];
        if (!text || end.location == NSNotFound) return;
        handle.readabilityHandler = nil;
        NSURL *url = [NSURL URLWithString:[text substringToIndex:end.location]];
        dispatch_async(dispatch_get_main_queue(), ^{ [weakSelf open:url]; });
    };
    NSError *error;
    if (![_server launchAndReturnError:&error]) [self stopped:error.localizedDescription];
}

- (void)open:(NSURL *)url {
    _home = url;
    [_web loadRequest:[NSURLRequest requestWithURL:url]];
}

- (void)stopped:(NSString *)reason {
    if (_quitting) return;
    NSAlert *alert = [NSAlert new];
    alert.messageText = @"YTracklist can’t continue";
    alert.informativeText = reason;
    [alert addButtonWithTitle:@"Quit"];
    [alert runModal];
    [NSApp terminate:nil];
}

- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)app { return YES; }
- (BOOL)applicationSupportsSecureRestorableState:(NSApplication *)app { return YES; }
- (void)applicationWillTerminate:(NSNotification *)note {
    _quitting = YES;
    if (_server.running) [_server terminate];
}

// Links open in the default browser; only YTracklist's own page loads here.
- (void)webView:(WKWebView *)view decidePolicyForNavigationAction:(WKNavigationAction *)action
                                                  decisionHandler:(void (^)(WKNavigationActionPolicy))decide {
    NSURL *url = action.request.URL;
    if (action.targetFrame && [url.host isEqual:_home.host] && [url.port isEqual:_home.port])
        return decide(WKNavigationActionPolicyAllow);
    if ([url.scheme isEqual:@"https"]) [NSWorkspace.sharedWorkspace openURL:url];
    decide(WKNavigationActionPolicyCancel);
}

- (void)webView:(WKWebView *)view runOpenPanelWithParameters:(WKOpenPanelParameters *)parameters
     initiatedByFrame:(WKFrameInfo *)frame completionHandler:(void (^)(NSArray<NSURL *> *))done {
    NSOpenPanel *panel = [NSOpenPanel openPanel];
    panel.message = @"Choose a .txt, .md or .csv song list";
    [panel beginSheetModalForWindow:_window completionHandler:^(NSModalResponse r) {
        done(r == NSModalResponseOK ? panel.URLs : nil);
    }];
}

- (NSMenu *)makeMenu {
    NSMenu *bar = [NSMenu new];
    void (^add)(NSString *, NSArray *) = ^(NSString *title, NSArray *items) {
        NSMenu *menu = [[NSMenu alloc] initWithTitle:title];
        for (NSArray *i in items) {
            if (i.count) [menu addItemWithTitle:i[0] action:NSSelectorFromString(i[1]) keyEquivalent:i[2]];
            else [menu addItem:NSMenuItem.separatorItem];
        }
        NSMenuItem *holder = [NSMenuItem new];
        holder.submenu = menu;
        [bar addItem:holder];
    };
    add(@"YTracklist", @[ @[ @"About YTracklist", @"orderFrontStandardAboutPanel:", @"" ], @[],
                         @[ @"Hide YTracklist", @"hide:", @"h" ], @[],
                         @[ @"Quit YTracklist", @"terminate:", @"q" ] ]);
    // Without an Edit menu, Command-V does nothing in the page.
    add(@"Edit", @[ @[ @"Undo", @"undo:", @"z" ], @[ @"Redo", @"redo:", @"Z" ], @[],
                    @[ @"Cut", @"cut:", @"x" ], @[ @"Copy", @"copy:", @"c" ],
                    @[ @"Paste", @"paste:", @"v" ], @[ @"Select All", @"selectAll:", @"a" ] ]);
    add(@"Window", @[ @[ @"Minimize", @"performMiniaturize:", @"m" ], @[ @"Close", @"performClose:", @"w" ] ]);
    return bar;
}
@end

int main(void) {
    @autoreleasepool {
        NSApplication *app = NSApplication.sharedApplication;
        static AppDelegate *delegate;
        delegate = [AppDelegate new];
        app.delegate = delegate;
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        [app run];
    }
}
