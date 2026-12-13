# Quy trình đánh giá AI/PAD (chưa có dữ liệu khuôn mặt hợp lệ)

Đợt khắc phục 20/11/2026 không dùng ảnh sinh viên, không tải bộ mặt người từ Internet, không huấn luyện hoặc đổi threshold/model. YuNet/SFace hiện không triển khai PAD/liveness. Ngưỡng, quality và cosine consistency không chứng minh người sống.

`ai_engine.security_evaluate` dùng cùng model paths/threshold với backend, nhận manifest theo `shared/ai_security_protocol.example.json`. Mẫu giữ `rights_confirmed=false`; không điền true nếu chưa có quyền và đồng ý phù hợp. Dữ liệu nằm ngoài Git/public, dùng mã giả, không ghi mặt/vector/đường dẫn vào kết quả.

1. Mỗi người 3–5 ảnh đăng ký độc lập, tối thiểu hai người. Ảnh probe phải từ lần chụp khác và không trùng byte với enrollment; không chia một ảnh thành hai file để tự tạo tập đánh giá.
2. Probe bona-fide: người đã đăng ký và người ngoài gallery được phép tham gia; các điều kiện normal, low_light, bright, angle, blur. Ghi trial_id cho chuỗi cùng điều kiện/người.
3. Probe tấn công có kiểm soát: ảnh in, màn hình và video phát lại của người đã đồng ý cho mục đích này. Trích frame từ tình huống thật, đặt attack=print/screen/video; không dùng video có sẵn giả làm camera live. Có thể lặp byte chỉ trong cùng trial tấn công; không lặp enrollment hoặc bona-fide để tăng giả số mẫu.
4. Chạy `python -B -m ai_engine.security_evaluate --manifest <private-dataset>/protocol.json`. Thiếu quyền/tập độc lập, model hoặc dữ liệu đăng ký không đạt thì trả NOT EVALUATED, metrics null. Không tự chọn hoặc ghi threshold mới.
5. Báo cáo định nghĩa FAR (unknown bona-fide bị gán gallery), FRR end-to-end (known không được xác định đúng, gồm sai ID/quality failure), spoof accept theo frame, median/p95 và độ ổn định theo trial/điều kiện. Báo cáo rõ thiếu loại tấn công/điều kiện; frame cùng video có tương quan, không coi chúng là các thử nghiệm người độc lập. Chưa có kết quả người thật trong repository.

Benchmark thật đã chạy 10 frame tổng hợp/mỗi độ phân giải, 30 vector giả, CPU (không có khuôn mặt): median/p95 640×480 **8,2/9,4 ms**, 800×600 **10,0/10,5 ms**, 1280×720 **10,4/10,8 ms**, 1920×1080 **17,7/18,4 ms**. SFace forward trên crop noise: **3,15/3,80 ms**. Đây chỉ là chi phí đường xử lý tổng hợp, không phải độ chính xác, chống giả mạo hoặc tốc độ lớp học thật. FAR/FRR/PAD/ánh sáng/góc mặt người thật: **NOT EVALUATED**.

Sau khi có dữ liệu và đánh giá, cân nhắc PAD đã được kiểm chứng kết hợp challenge chủ động phía server (nonce, thời hạn, chuỗi động tác ngẫu nhiên), giám sát vùng camera và kiểm soát nguồn frame. Chỉ yêu cầu quay đầu/chớp mắt hoặc hash ảnh không đủ chống mọi replay/deepfake. Giữ người giảng viên đối chiếu/xác nhận, lựa chọn điểm danh thủ công và đánh giá lại sai số/bias trước vận hành sinh trắc học thật.
