// Offline conversion only. Odoo serves the generated files without Node or FFmpeg.
const path = require('node:path')
const fs = require('node:fs')
const { execFileSync } = require('node:child_process')
const sharp = require('sharp')

const src = path.resolve(__dirname, '../addons/indigo_collection/static/src')
const theme = path.resolve(__dirname, '../addons/indigo_theme/static/src/img')
const gallery = path.join(src, 'installed/retouched')
const output = path.join(src, 'responsive')

async function variants(original, name, widths) {
    for (const width of widths) {
        const dest = path.join(output, name + '-' + width + '.webp')
        const info = await sharp(original).rotate()
            .resize({ width, withoutEnlargement: true, kernel: 'lanczos3' })
            .webp({ quality: 92, effort: 5, smartSubsample: true }).toFile(dest)
        if (info.width !== width) throw Error('Source too small for ' + dest)
        console.log(path.basename(dest), info.size)
    }
}

async function build() {
    fs.mkdirSync(output, {recursive: true})
    for (const id of ['dd-01', 'sd-04', 'sl-01', 'dd-04']) {
        // For dd-04 the original 933 px JPEG is lighter than the 900 px WebP.
        await variants(path.join(theme, 'gallery', id + '.jpg'), 'type-' + id,
            id === 'dd-04' ? [560] : [560, 900])
    }
    for (const name of ['workshop-craftsman-side', 'dealer-program-hero']) {
        await variants(path.join(theme, 'photo', name + '.jpg'), name, [880, 1376])
    }
    for (const file of fs.readdirSync(gallery).filter(f => f.endsWith('.webp'))) {
        await variants(path.join(gallery, file), path.basename(file, '.webp'), [480, 800])
    }
    for (const name of ['day', 'night']) {
        execFileSync('ffmpeg', [
            '-nostdin', '-loglevel', 'error', '-y', '-i', name + '.mp4', '-an',
            '-vf', 'scale=480:854:flags=lanczos,setsar=1', '-c:v', 'libvpx-vp9',
            '-threads', '2', '-row-mt', '1', '-speed', '3', '-b:v', '0', '-crf', '29',
            '-pix_fmt', 'yuv420p', name + '-480.webm',
        ], { cwd: path.join(src, 'films'), stdio: 'inherit', windowsHide: true })
    }
}

build().catch(error => { console.error(error); process.exitCode = 1 })
