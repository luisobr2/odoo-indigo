(() => {
    'use strict'
    const home = document.querySelector('.id-home')
    if (!home) return
    const pair = home.querySelector('.id-pair')
    const loops = [...pair.querySelectorAll('video')]
    const toggle = pair.querySelector('.id-motion')
    const cinema = home.querySelector('.id-cinema')
    const film = cinema.querySelector('video')
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)')
    let enabled = !reduced.matches && !navigator.connection?.saveData
    let visible = false
    let revision = 0

    // Respect a manual pause across scrolling, tab changes and film playback.
    function sync() {
        const cycle = ++revision
        toggle.textContent = enabled ? 'Ⅱ' : '▶'
        toggle.setAttribute('aria-label', enabled ? 'Pause videos' : 'Play videos')
        if (!visible || document.hidden || cinema.open || !enabled) {
            loops.forEach(video => video.pause())
            return
        }
        for (const video of loops) {
            video.muted = true
            if (!video.src) video.src = video.dataset.file
            video.play().catch(() => {
                if (cycle === revision) {
                    enabled = false
                    sync()
                }
            })
        }
    }

    toggle.addEventListener('click', () => {
        enabled = !enabled
        sync()
    })
    new IntersectionObserver(([entry]) => {
        visible = entry.isIntersecting
        sync()
    }, {threshold: 0.05}).observe(pair)
    document.addEventListener('visibilitychange', sync)
    reduced.addEventListener('change', () => {
        enabled = !reduced.matches && !navigator.connection?.saveData
        sync()
    })

    home.querySelectorAll('[data-film]').forEach(button => {
        button.addEventListener('click', () => {
            cinema.showModal()
            sync()
            const file = '/indigo_collection/static/src/films/' + button.dataset.film
            film.src = file + '.mp4'
            film.poster = file + '.jpg'
            film.play().catch(() => { /* Native controls remain available. */ })
        })
    })
    cinema.querySelector('button').addEventListener('click', () => cinema.close())
    cinema.addEventListener('click', event => {
        if (event.target === cinema) cinema.close()
    })
    cinema.addEventListener('close', () => {
        film.pause()
        film.removeAttribute('src')
        film.load()
        sync()
    })

    for (const card of home.querySelectorAll('.id-product')) {
        const img = card.querySelector('img')
        const fit = () => {
            const square = img.naturalWidth === 1024 && img.naturalHeight === 1024
            card.classList.toggle('id-square', square)
        }
        img.addEventListener('load', fit)
        if (img.complete) fit()
        const swatches = card.querySelectorAll('[data-tone]')
        swatches.forEach(button => button.addEventListener('click', () => {
            swatches.forEach(other => other.setAttribute('aria-pressed', String(other === button)))
            img.alt = button.getAttribute('aria-label')
            img.src = button.dataset.src
            card.querySelector('small span').textContent = button.dataset.tone.replace('_', ' ')
            card.querySelectorAll('a').forEach(link => link.href = button.dataset.link)
        }))
    }
})()
