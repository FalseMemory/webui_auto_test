def open_expense_page(page, url):
    page.goto(url)
    return (
        page.get_by_label('申请人'),
        page.get_by_label('金额'),
        page.get_by_label('事由'),
        page.get_by_role('button', name='提交报销单'),
    )
