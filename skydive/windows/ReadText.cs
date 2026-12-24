using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using Windows.Graphics.Imaging;
using Windows.Media.Ocr;
using Windows.Globalization;
using System.Runtime.InteropServices.WindowsRuntime;

static class LocalText {
    public static async Task<List<Item>> Lines(Bitmap bitmap,Point offset) {
        var result=new List<Item>();
        var language=OcrEngine.AvailableRecognizerLanguages.FirstOrDefault(l=>l.LanguageTag.StartsWith("ko"));
        var engine=language==null?OcrEngine.TryCreateFromUserProfileLanguages():OcrEngine.TryCreateFromLanguage(language);
        if(engine==null||bitmap.Width>OcrEngine.MaxImageDimension||bitmap.Height>OcrEngine.MaxImageDimension)
            throw new InvalidOperationException("OCR");
        var data=bitmap.LockBits(new Rectangle(0,0,bitmap.Width,bitmap.Height),ImageLockMode.ReadOnly,PixelFormat.Format32bppArgb);
        var bytes=new byte[bitmap.Width*bitmap.Height*4];
        try { Marshal.Copy(data.Scan0,bytes,0,bytes.Length); } finally {bitmap.UnlockBits(data);}
        using(var image=new SoftwareBitmap(BitmapPixelFormat.Bgra8,bitmap.Width,bitmap.Height,BitmapAlphaMode.Ignore)){
            using(var output=new Windows.Storage.Streams.DataWriter()) {
                output.WriteBytes(bytes);
                image.CopyFromBuffer(output.DetachBuffer());
            }
            Array.Clear(bytes,0,bytes.Length);
            var job=engine.RecognizeAsync(image);
            for(int i=0;job.Status==Windows.Foundation.AsyncStatus.Started;i++){
                if(i>=1000){job.Cancel();throw new TimeoutException();}
                await Task.Delay(10);
            }
            var reading=job.GetResults();
            foreach(var line in reading.Lines.Take(200)) {
                var area=Rectangle.Empty;
                foreach(var word in line.Words) {
                    var w=word.BoundingRect;
                    var r=new Rectangle(offset.X+(int)w.X,offset.Y+(int)w.Y,(int)w.Width,(int)w.Height);
                    area=area.IsEmpty?r:Rectangle.Union(area,r);
                }
                if(!area.IsEmpty&&!String.IsNullOrWhiteSpace(line.Text))
                    result.Add(new Item{Role="문자",Name=line.Text,Area=area,Verb="표시"});
            }
        }
        return result;
    }
}
