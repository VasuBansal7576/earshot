// Decode a screenshot with Core Image. No camera or network access.
#import <CoreImage/CoreImage.h>
#import <Foundation/Foundation.h>

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc != 2)
            return 2;
        NSString *path = [NSString stringWithUTF8String:argv[1]];
        CIImage *image = [CIImage imageWithContentsOfURL:[NSURL fileURLWithPath:path]];
        if (!image)
            return 3;
        CIDetector *scanner = [CIDetector detectorOfType:CIDetectorTypeQRCode
                                                  context:nil
                                                  options:@{CIDetectorAccuracy: CIDetectorAccuracyHigh}];
        NSArray *found = [scanner featuresInImage:image];
        if (found.count != 1)
            return 4;
        CIQRCodeFeature *qr = found[0];
        NSData *expected = [[NSFileHandle fileHandleWithStandardInput] readDataToEndOfFile];
        NSString *url = [[NSString alloc] initWithData:expected encoding:NSUTF8StringEncoding];
        return [qr.messageString isEqualToString:url] ? 0 : 5;
    }
}
