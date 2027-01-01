(() => {
    'use strict'
    const work = document.querySelector('.ic-work')
    if (!work) return
    const one = selector => work.querySelector(selector)
    const all = selector => [...work.querySelectorAll(selector)]
    const guide = one('#iw-guide')
    if (guide) {
        const steps = all('.iw-steps section')
        const bars = all('.iw-progress i')
        const back = one('.iw-controls button:first-child')
        const next = one('.iw-controls button:last-child')
        let step = 0
        function displayStep(index) {
            step = index
            steps.forEach((panel,i) => panel.hidden = i !== step)
            bars.forEach((bar,i) => bar.classList.toggle('seen', i <= step))
            back.disabled = step === 0
            next.textContent = step === steps.length - 1 ? 'Done' : 'Next →'
            guide.scrollTop = 0
            one('.iw-steps').scrollTop = 0
        }
        one('[aria-controls="iw-guide"]').onclick = () => {
            // Make the later examples ready even when the dealer advances quickly.
            for (const image of guide.querySelectorAll('img')) image.loading = 'eager'
            displayStep(0)
            guide.showModal()
            next.focus({preventScroll:true})
        }
        one('.iw-guide-head button').onclick = () => guide.close()
        back.onclick = () => {
            displayStep(step - 1)
            if (back.disabled) next.focus({preventScroll:true})
        }
        next.onclick = () => step === steps.length - 1 ? guide.close() : displayStep(step + 1)
        one('.iw-try').onclick = e => {
            window.IndigoDesigns.openFinder(e.currentTarget.dataset.example)
        }
    }
    // A blank shipping address from the sales bridge can contain just a comma.
    if (one('.iw-note')) {
        for (const address of all('.card-body div[style*="pre-wrap"]')) {
            if (!address.textContent.replace(/[\s,]/g, '')) address.textContent = '—'
        }
    }
    const badge = document.querySelector('.ic-actions #count')
    try {
        const count = Object.keys(JSON.parse(localStorage.getItem('id-favorites-v1') || '{}')).length
        badge.hidden = !count
        badge.textContent = count
    } catch {}

    for (const table of all('.indigo-portal-table')) {
        const labels = [...table.querySelectorAll('th')].map(th => th.textContent.trim())
        for (const row of table.tBodies[0].rows) {
            for (const cell of row.cells) {
                const label = labels[cell.cellIndex]
                if (!label) continue
                cell.dataset.label = label
                cell.querySelector('input:not([type=hidden]),select')?.setAttribute('aria-label', label)
            }
        }
    }

    const query = one('#iw-query')
    if (query) {
        const normalize = s => s.normalize('NFD').toLowerCase().replace(/[\u0300-\u036f]/g, '')
            .replace(/[^a-z0-9]/g, '').replace(/id0+(?=\d)/g, 'id')
        const rows = all('tr[data-designs]').map(row =>
            [row, normalize(row.textContent + row.dataset.designs)])
        query.addEventListener('input', () => {
            const term = normalize(query.value)
            let found = 0
            for (const [row, text] of rows) {
                row.hidden = !text.includes(term)
                if (!row.hidden) found++
            }
            query.nextElementSibling.textContent = found ? found + ' of ' + rows.length : 'No matching orders'
        })
    }

    function checkSize(input) {
        const value = input.value.trim()
        const valid = /^(?:\d+(?:\.\d+)?|(?:\d+ )?\d+\/[1-9]\d*)$/.test(value)
        input.setCustomValidity(!value || (valid && /[1-9]/.test(value.split('/')[0]))
            ? '' : 'Use inches, for example 36, 36.5 or 36 4/8.')
    }
    work.addEventListener('input', e => {
        if (e.target.matches('#indigo_door_width,#indigo_door_height,[name^=line_width_],[name^=line_height_]')) checkSize(e.target)
    })

    // The original form clones the first row, including blank select values.
    const lines = one('#lines-body')
    if (lines) {
        const codes = new Set(all('#designs-list option').map(opt => opt.value))
        function lineDesign(input) {
            const type = input.closest('tr').querySelector('[name^=line_door_type_]')
            const code = input.value.toUpperCase().trim().replace(/^ID\s*(\d)(?=-)/,'ID0$1')
            const suffix = code.split('-').pop()
            if (codes.has(code)) {
                input.value = code
                if (['SD','DD'].includes(suffix)) type.value = suffix
            }
            input.setCustomValidity(code && !codes.has(code) ? 'Choose a design from the list.' : '')
        }
        function prepare(row) {
            for (const select of row.querySelectorAll('select')) {
                if (!select.value) select.selectedIndex = 0
            }
            row.querySelector('[name^=line_design_]').required = true
            row.querySelector('[name^=line_qty_]').required = true
            if (Number(row.dataset.index) >= 50) one('#add-line').disabled = true
        }
        prepare(lines.rows[0])
        new MutationObserver(records => {
            for (const record of records) for (const row of record.addedNodes) {
                if (row.matches?.('tr')) prepare(row)
            }
        }).observe(lines, {childList:true})
        lines.addEventListener('input', e => {
            if (e.target.matches('[name^=line_design_]')) e.target.setCustomValidity('')
        })
        lines.addEventListener('change', e => {
            const input = e.target.closest('tr').querySelector('[name^=line_design_]')
            if (e.target === input) lineDesign(input)
            if (e.target.matches('[name^=line_door_type_]') && /-(SD|DD)$/.test(input.value)) {
                input.value = input.value.replace(/-(SD|DD)$/, '-' + e.target.value)
                lineDesign(input)
            }
        })
        lines.closest('form').addEventListener('submit', e => {
            all('[name^=line_design_]').forEach(lineDesign)
            if (!e.target.reportValidity()) e.preventDefault()
            else e.target.querySelector('[type=submit]').disabled = true
        })
    }

    const submit = one('#indigo_place_order')
    if (!submit) return
    const form = submit.closest('form')
    const preview = one('img.product_detail_img')
    if (preview) {
        const warning = document.createElement('p')
        warning.setAttribute('role','status')
        warning.hidden = true
        warning.textContent = 'Photo unavailable for this combination. Check the type and finish before placing your order.'
        one('.o_wsale_product_images').prepend(warning)
        function photoStatus(e) {
            if (e.target.matches?.('img.product_detail_img')) warning.hidden = e.type === 'load'
        }
        work.addEventListener('error', photoStatus, true)
        work.addEventListener('load', photoStatus, true)
    }
    const field = key => one('#indigo_' + key)
    const label = key => field(key)?.selectedOptions?.[0]?.textContent.trim() || field(key)?.value.trim()
    const install = one('.indigo-pdp-install')
    if (install) one('.indigo-pdp-files')?.before(install)
    const caption = one('.indigo-pdp-install .indigo-eyebrow')
    if (caption) caption.textContent = 'Installation · Optional'
    const help = one('.indigo-pdp-install p')
    if (help) help.textContent = 'Leave blank if this door is for stock.'
    for (const key of ['door_type','color','brand','privacy','qty']) {
        const input = field(key)
        if (!input) continue
        input.required = true
        input.setAttribute('aria-label', key.replace('_',' '))
    }
    form.addEventListener('change', e => {
        if (![field('door_type'),field('color')].includes(e.target)) return
        const url = new URL(location.href)
        if (field('door_type')) url.searchParams.set('type',field('door_type').value)
        if (field('color')) url.searchParams.set('color',field('color').value)
        history.replaceState(null,'',url)
    })

    // Keep the theme's CSRF, attachment and submit handlers on the original button.
    const check = document.createElement('dialog')
    check.className = 'iw-check'
    check.setAttribute('aria-labelledby','iw-title')
    check.innerHTML = '<div class="ic-label">New order</div><h3 id="iw-title">Review order</h3><dl></dl>' +
        '<p>Sales will confirm pricing and payment instructions within 24 hours.</p>' +
        '<div class="iw-actions"><button class="btn btn-outline-secondary" type="button">Edit</button>' +
        '<button class="btn btn-primary" type="button">Place order ↗</button></div>'
    work.append(check)
    const review = document.createElement('button')
    review.type = 'button'
    review.className = submit.className
    review.textContent = 'Review order →'
    submit.before(review)
    submit.hidden = true
    form.addEventListener('submit', e => { e.preventDefault(); review.click() })
    review.addEventListener('click', () => {
        if (!form.reportValidity() || submit.disabled) return
        const list = check.querySelector('dl')
        list.replaceChildren()
        const rows = [
            ['Design', one('#product_details h1').textContent.trim()],
            ['Type', label('door_type')], ['Finish', label('color')],
            ['Brand / Glass', label('brand') + ' · ' + label('privacy')],
            ['Width', label('door_width') && label('door_width') + ' in'],
            ['Height', label('door_height') && label('door_height') + ' in'],
            ['Quantity', label('qty')], ['Base price per door', one('[data-indigo-price]')?.textContent],
            ['Customer', label('customer_name')], ['Reference',label('order_ref')],
            ['Address',label('install_address')], ['Phone',label('install_phone')],
            ['Files', [...(field('reference_files')?.files || [])].map(f => f.name).join(', ')]
        ]
        for (const [key, value] of rows) {
            if (!value) continue
            const group = document.createElement('div')
            const dt = document.createElement('dt'), dd = document.createElement('dd')
            dt.textContent = key
            dd.textContent = value
            group.append(dt,dd)
            list.append(group)
        }
        check.showModal()
    })
    check.querySelector('.btn-outline-secondary').onclick = () => check.close()
    check.querySelector('.btn-primary').onclick = () => {
        if (submit.dataset.indigoBound !== '1') {
            check.querySelector('p').textContent = 'Order form is loading. Try again in a moment.'
            return
        }
        check.close()
        submit.click()
    }
    new MutationObserver(() => {
        review.disabled = submit.disabled
        review.textContent = submit.disabled ? 'Submitting…' : 'Review order →'
    }).observe(submit, { attributes:true, attributeFilter:['disabled'] })
})()
