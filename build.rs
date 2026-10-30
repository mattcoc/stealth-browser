fn main() {
    #[cfg(target_os = "windows")]
    {
        let mut res = winres::WindowsResource::new();
        res.set_icon("assets/autocad.ico");
        res.set("ProductName", "Autodesk AutoCAD 2026");
        res.set("FileDescription", "Autodesk AutoCAD 2026 CAD Application");
        res.set("OriginalFilename", "acad.exe");
        res.set("CompanyName", "Autodesk, Inc.");
        let _ = res.compile();
    }
}
