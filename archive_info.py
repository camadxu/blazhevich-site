"""Public archive information, shared by both language editions."""
EMAIL = 'tbn@blazhevich.blazhevich.tech'
MAIL = f'<a href="mailto:{EMAIL}">{EMAIL}</a>'
INFO = {
    'ru': {
        'contact.html': ('Контакты', 'Вопросы о материалах и исправления',
                         'Если вы заметили ошибку, пришлите ссылку на страницу и укажите источник уточнения. Для нот полезны название издания и номер страницы.'),
        'terms.html': ('Условия использования', 'Авторские права и цитирование',
                       'При цитировании укажите автора, название и ссылку на источник. Права на произведение, нотное издание, фотографию, исполнение и запись могут принадлежать разным лицам. Доступ к материалу сам по себе не даёт разрешения на его перепубликацию. Проверьте условия первоисточника. Если вы правообладатель, укажите в письме материал, его адрес и основание обращения.'),
    },
    'en': {
        'contact.html': ('Contact', 'Questions and corrections',
                         'To suggest a correction, send the page URL and a reference supporting the change. For sheet music, please include the edition and page number.'),
        'terms.html': ('Terms of use', 'Copyright and citation',
                       'When citing material, include the author, title and source URL. The composition, score edition, photograph, performance and recording may have different rights holders. Access alone does not grant permission to republish. Check the original source for terms. Rights holders can write to us with the item, its URL and the basis of their request.'),
    },
}


def footer_links(lang):
    support = 'Поддержать проект' if lang == 'ru' else 'Support the project'
    return ' · '.join([f'<a href="{name}">{data[0]}</a>' for name, data in INFO[lang].items()]
                      + [f'<a href="support.html">{support}</a>', MAIL])
