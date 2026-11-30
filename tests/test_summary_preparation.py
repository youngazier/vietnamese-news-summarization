import pytest
from app.services.summary_preparation import prepare_source


@pytest.mark.parametrize("abbreviation", ["TP.", "TS.", "ThS.", "PGS.", "GS.", "UBND.", "HĐND."])
def test_numbering_keeps_abbreviation_with_following_text(abbreviation):
    first = f"Đại diện {abbreviation} Bình Minh đã phát biểu."
    second = "Cuộc họp kết thúc đúng giờ."

    assert prepare_source(f"{first} {second}").numbered_sentences == (
        f"[1] {first}",
        f"[2] {second}",
    )


def test_numbering_handles_initials_and_thousand_separators():
    first = "Ông Đ. N. An và bà A\u0301. Mai kiểm đếm 1.500 phiếu."
    second = "Tổng số phiếu là 1.234.567."
    third = "Anh ấy hỏi lại à."

    assert prepare_source(f"{first} {second} {third} Đúng vậy!").numbered_sentences == (
        f"[1] {first}",
        f"[2] {second}",
        f"[3] {third}",
        "[4] Đúng vậy!",
    )


def test_preparation_removes_related_reading_and_trailing_bylines():
    lead = "Mục “Xem thêm” nằm ở cuối trang. Thư viện khai mạc hôm nay."
    heading = "Lịch hoạt động"
    final = "Thư viện mở cửa mỗi sáng"
    prepared = prepare_source(
        f"{lead}\n\n>>> XEM  THÊM – Tin khác\n\n{heading}\n\n{final}"
        "\n\nNGUYỄN VĂN AN\nBài và ảnh: Minh Anh\n\nXem thêm\n"
    )

    assert prepared.text == f"{lead}\n\n{heading}\n\n{final}"
    assert prepared.numbered_sentences == (
        "[1] Mục “Xem thêm” nằm ở cuối trang.",
        "[2] Thư viện khai mạc hôm nay.",
        f"[3] {heading}",
        f"[4] {final}",
    )


def test_preparation_preserves_interior_name_and_final_prose():
    source = "Nguyễn Văn An\n\nNgười dân đã đến thư viện.\n\nPhạm vi mở rộng vào tháng sau"

    assert prepare_source(source).text == source


def test_preparation_preserves_reporting_that_starts_with_xem_them():
    lead = "Cảnh sát đã mở cuộc điều tra."
    first = "Xem thêm hai đoạn video, điều tra viên xác định được biển số xe."
    second = "Họ tìm thấy chiếc xe sáng nay."
    prepared = prepare_source(
        f"{lead}\n\n{first} {second}\n\nXem thêm: Tin mới"
        "\n\nXem thêm tại https://example.com/tin-moi"
    )

    assert prepared.text == f"{lead}\n\n{first} {second}"
    assert prepared.numbered_sentences == (f"[1] {lead}", f"[2] {first}", f"[3] {second}")


def test_preparation_can_return_empty_source():
    prepared = prepare_source("Xem thêm: Bài khác\n\nTác giả: Nguyễn Văn An")

    assert prepared.text == ""
    assert prepared.numbered_sentences == ()
