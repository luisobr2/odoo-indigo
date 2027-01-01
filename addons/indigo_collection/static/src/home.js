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
    let ready = false

    function setSource(video) {
        const width = Math.max(video.clientWidth, video.clientHeight * 9 / 16)
        const compact = window.innerWidth <= 760 && width * window.devicePixelRatio <= 480
        if (compact && video.canPlayType('video/webm; codecs="vp9"')) {
            const source = document.createElement('source')
            source.type = 'video/webm; codecs="vp9"'
            source.src = video.dataset.file.replace('.mp4', '-480.webm')
            video.append(source)
        }
        const original = document.createElement('source')
        original.type = 'video/mp4'
        original.src = video.dataset.file
        video.append(original)
    }

    // Respect a manual pause across scrolling, tab changes and film playback.
    function sync() {
        const cycle = ++revision
        toggle.textContent = enabled ? 'Ⅱ' : '▶'
        toggle.setAttribute('aria-label', enabled ? 'Pause videos' : 'Play videos')
        if (!ready || !visible || document.hidden || cinema.open || !enabled) {
            loops.forEach(video => video.pause())
            return
        }
        for (const video of loops) {
            video.muted = true
            if (!video.querySelector('source')) setSource(video)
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
    // Let the first still frames paint before fetching either movie.
    Promise.all(loops.map(video => {
        const poster = new Image()
        poster.src = video.poster
        return poster.decode().catch(() => {})
    })).then(() => requestAnimationFrame(() => requestAnimationFrame(() => {
        ready = true
        sync()
    })))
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
            card.classList.toggle('id-flat', img.naturalWidth > 0 && img.naturalWidth === img.naturalHeight)
        }
        img.addEventListener('load', fit)
        if (img.complete) fit()
        const swatches = card.querySelectorAll('[data-tone]')
        swatches.forEach(button => button.addEventListener('click', () => {
            swatches.forEach(other => other.setAttribute('aria-pressed', String(other === button)))
            img.alt = button.getAttribute('aria-label')
            img.srcset = button.dataset.preview ? window.IndigoDesigns.previewSet(button.dataset.src) : ''
            img.src = button.dataset.src
            card.querySelector('small span').textContent = button.dataset.tone.replace('_', ' ')
            card.querySelectorAll('a').forEach(link => link.href = button.dataset.link)
        }))
    }
})()
