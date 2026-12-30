def submit_expense(page, url, applicant, amount, reason):
    applicant_input, amount_input, reason_input, submit_button = open_expense_page(page, url)
    fill_field(applicant_input, applicant)
    fill_field(amount_input, amount)
    fill_field(reason_input, reason)
    press_submit(submit_button)
