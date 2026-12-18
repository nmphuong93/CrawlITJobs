from crawlit.processing.salary import parse_salary


def test_parse_salary_vietnamese_variants():
    r1 = parse_salary("15 - 20 triệu")
    assert (r1.salary_min_vnd, r1.salary_max_vnd, r1.is_negotiable) == (15_000_000, 20_000_000, False)

    r2 = parse_salary("Tới 25 triệu")
    assert (r2.salary_min_vnd, r2.salary_max_vnd, r2.is_negotiable) == (None, 25_000_000, False)

    r3 = parse_salary("1,000 - 1,500 USD", usd_to_vnd=25_000)
    assert (r3.salary_min_vnd, r3.salary_max_vnd, r3.is_negotiable) == (25_000_000, 37_500_000, False)

    r4 = parse_salary("Thỏa thuận")
    assert (r4.salary_min_vnd, r4.salary_max_vnd, r4.is_negotiable) == (None, None, True)

    r5 = parse_salary("Từ 12 triệu")
    assert (r5.salary_min_vnd, r5.salary_max_vnd, r5.is_negotiable) == (12_000_000, None, False)

    r6 = parse_salary(None)
    assert (r6.salary_min_vnd, r6.salary_max_vnd, r6.is_negotiable) == (None, None, True)
