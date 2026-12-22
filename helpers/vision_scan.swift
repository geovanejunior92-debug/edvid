// Lê rosto e texto queimado de um vídeo com o Vision do macOS (local, sem rede).
// Uso: vision_scan <video> <passo_s> [ini] [fim]
// Saída: uma linha JSON por quadro, coordenadas de 0 a 1 com origem no ALTO à esquerda:
// {"t":1.5,"faces":[[x,y,w,h,conf]],"text":[[x,y,w,h,"texto"]]}
import AVFoundation
import Foundation
import Vision

let a = CommandLine.arguments
guard a.count >= 3, let passo = Double(a[2]), passo > 0 else {
    FileHandle.standardError.write("uso: vision_scan <video> <passo_s> [ini] [fim]\n".data(using: .utf8)!)
    exit(2)
}
let asset = AVURLAsset(url: URL(fileURLWithPath: a[1]))
let gen = AVAssetImageGenerator(asset: asset)
gen.appliesPreferredTrackTransform = true
gen.maximumSize = CGSize(width: 720, height: 1600)
let tol = CMTime(seconds: min(0.04, passo / 3), preferredTimescale: 600)
gen.requestedTimeToleranceBefore = tol
gen.requestedTimeToleranceAfter = tol

let sem = DispatchSemaphore(value: 0)
Task {
    let dur = (try? await asset.load(.duration).seconds) ?? 0
    guard dur > 0 else {
        FileHandle.standardError.write("vídeo ilegível: \(a[1])\n".data(using: .utf8)!)
        exit(3)
    }
    let ini = a.count > 3 ? Double(a[3]) ?? 0 : 0
    let fim = min(a.count > 4 ? Double(a[4]) ?? dur : dur, dur)
    var t = ini
    while t < fim {
        if let img = try? await gen.image(at: CMTime(seconds: t, preferredTimescale: 600)).image {
            let rostos = VNDetectFaceRectanglesRequest()
            let texto = VNRecognizeTextRequest()
            texto.recognitionLevel = .accurate
            texto.usesLanguageCorrection = false
            texto.recognitionLanguages = ["pt-BR", "en-US"]
            texto.minimumTextHeight = 0.012
            try? VNImageRequestHandler(cgImage: img).perform([rostos, texto])
            func caixa(_ r: CGRect) -> [Double] {
                [r.minX, 1 - r.maxY, r.width, r.height].map { (Double($0) * 10000).rounded() / 10000 }
            }
            let f = (rostos.results ?? []).map { caixa($0.boundingBox) + [Double($0.confidence)] }
            let x: [[Any]] = (texto.results ?? []).compactMap { o in
                guard let c = o.topCandidates(1).first, c.confidence >= 0.3 else { return nil }
                return caixa(o.boundingBox) as [Any] + [c.string]
            }
            let linha: [String: Any] = ["t": (t * 1000).rounded() / 1000, "faces": f, "text": x]
            if let d = try? JSONSerialization.data(withJSONObject: linha) {
                FileHandle.standardOutput.write(d + "\n".data(using: .utf8)!)
            }
        }
        t += passo
    }
    sem.signal()
}
sem.wait()
