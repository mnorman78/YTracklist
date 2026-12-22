// Draws the app icon: a track list with a play mark. Usage: icon <output.png>
#import <Cocoa/Cocoa.h>

static NSColor *color(int hex) {
    return [NSColor colorWithDeviceRed:(hex >> 16) / 255.0 green:(hex >> 8 & 255) / 255.0 blue:(hex & 255) / 255.0 alpha:1];
}
static void box(CGFloat x, CGFloat y, CGFloat w, CGFloat h, CGFloat r) {
    [[NSBezierPath bezierPathWithRoundedRect:NSMakeRect(x, y, w, h) xRadius:r yRadius:r] fill];
}

int main(int argc, char **argv) {
    @autoreleasepool {
        NSBitmapImageRep *rep = [[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL pixelsWide:1024 pixelsHigh:1024
            bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace bytesPerRow:0 bitsPerPixel:0];
        NSGraphicsContext.currentContext = [NSGraphicsContext graphicsContextWithBitmapImageRep:rep];
        [color(0x0b6b57) setFill];
        box(100, 100, 824, 824, 185);
        [color(0xe8f5f0) setFill];
        box(250, 668, 524, 64, 32);
        box(250, 480, 300, 64, 32);
        box(250, 292, 300, 64, 32);
        [color(0x7fe3c8) setFill];
        NSBezierPath *play = [NSBezierPath bezierPath];
        [play moveToPoint:NSMakePoint(630, 560)];
        [play lineToPoint:NSMakePoint(630, 276)];
        [play lineToPoint:NSMakePoint(850, 418)];
        [play closePath];
        [play fill];
        NSData *png = [rep representationUsingType:NSBitmapImageFileTypePNG properties:@{}];
        return [png writeToFile:@(argv[1]) atomically:YES] ? 0 : 1;
    }
}
