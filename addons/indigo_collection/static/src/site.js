(() => {
    'use strict'
    const header = document.querySelector('.ic-top')
    const page = document.querySelector('.ic-page')
    const viewer = page?.querySelector('.ic-view')
    if (viewer) setupGallery(page, viewer)
    if (!header) return
    const toggle = header.querySelector('.ic-toggle')
    const menu = open => {
        header.classList.toggle('ic-open', open)
        toggle.setAttribute('aria-expanded', String(open))
    }
    toggle.addEventListener('click', () => menu(!header.classList.contains('ic-open')))
    document.addEventListener('click', e => {
        if (!header.contains(e.target) || e.target.closest('a')) menu(false)
    })
    document.addEventListener('keydown', e => {
        if (e.key === 'Escape' && header.classList.contains('ic-open')) {
            menu(false)
            toggle.focus()
        }
    })
    if (!page) return
    try {
        const saved = JSON.parse(localStorage.getItem('id-favorites-v1') || '{}')
        const n = Object.keys(saved).length
        const badge = header.querySelector('#count')
        badge.textContent = n
        badge.hidden = !n
        badge.parentElement.classList.toggle('active', !!n)
    } catch {}
    const title = page.querySelector('h1')
    if (title) document.title = title.innerText.replace(/\s+/g,' ').trim() + ' | Indigo Decors'
})()

function setupGallery(page, viewer) {
    const cards = [...page.querySelectorAll('[data-kind]')]
    const sort = page.querySelector('.ic-sort')
    const filters = [...sort.querySelectorAll('button[data-group]')]
    const versions = viewer.querySelectorAll('button[data-version]')
    let group = cards, index = 0, version = 'enhanced'
    // Distribute row width by aspect ratio so the entire installation stays visible.
    const compact = matchMedia('(max-width: 760px)')
    function layoutPhotos() {
        const columns = compact.matches || group.length <= 4 ? 2 : 3
        for (let i = 0; i < group.length; i += columns) {
            const row = group.slice(i, i + columns)
            const ratios = row.map(card => {
                const img = card.querySelector('img')
                return Number(img.getAttribute('width')) / Number(img.getAttribute('height'))
            })
            const total = ratios.reduce((sum, r) => sum + r, 0)
            row.forEach((card, j) => {
                card.style.setProperty('--share', ratios[j] / total)
                card.style.setProperty('--spaces', row.length - 1)
            })
        }
    }
    compact.addEventListener('change', layoutPhotos)
    function display(i, selected = version) {
        index = (i + group.length) % group.length
        version = selected
        const photo = group[index].querySelector('img')
        const big = viewer.querySelector('img')
        const edited = photo.dataset.original !== photo.getAttribute('src')
        viewer.querySelector('.ic-versions').hidden = !edited
        big.src = version === 'original' ? photo.dataset.original : photo.src
        big.alt = photo.alt
        versions.forEach(btn => btn.setAttribute('aria-pressed', String(btn.dataset.version === version)))
        viewer.querySelector('span').textContent = photo.alt + '   /   ' + (index + 1) + ' of ' + group.length
    }
    function selectGroup(category) {
        if (!filters.some(btn => btn.dataset.group === category)) category = 'all'
        filters.forEach(btn => btn.setAttribute('aria-pressed', String(btn.dataset.group === category)))
        cards.forEach(card => {
            card.hidden = category !== 'all' && !card.dataset.kind.split(' ').includes(category)
        })
        group = cards.filter(card => !card.hidden)
        layoutPhotos()
    }
    selectGroup(new URLSearchParams(location.search).get('group'))
    sort.addEventListener('click', e => {
        const btn = e.target.closest('button[data-group]')
        if (!btn) return
        selectGroup(btn.dataset.group)
        const url = new URL(location.href)
        if (btn.dataset.group === 'all') url.searchParams.delete('group')
        else url.searchParams.set('group', btn.dataset.group)
        history.replaceState(history.state, '', url)
    })
    cards.forEach(card => card.addEventListener('click', () => {
        display(group.indexOf(card), 'enhanced')
        viewer.showModal()
    }))
    versions.forEach(btn => btn.addEventListener('click', () => display(index, btn.dataset.version)))
    viewer.addEventListener('click', e => {
        const button = e.target.closest('[data-step]')
        if (e.target === viewer || button?.dataset.step === '0') viewer.close()
        else if (button) display(index + Number(button.dataset.step))
    })
    viewer.addEventListener('keydown', e => {
        if (e.key === 'ArrowRight') display(index + 1)
        if (e.key === 'ArrowLeft') display(index - 1)
    })
}
