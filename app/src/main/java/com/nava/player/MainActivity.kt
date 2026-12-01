package com.nava.player

import android.Manifest
import android.content.ContentUris
import android.content.pm.PackageManager
import android.database.Cursor
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.MediaStore
import android.view.Gravity
import android.view.View
import android.widget.*
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.media3.common.MediaItem
import androidx.media3.exoplayer.ExoPlayer
import java.util.concurrent.TimeUnit

 data class Song(val id: Long, val title: String, val artist: String, val uri: Uri)

class MainActivity : AppCompatActivity() {
    private lateinit var player: ExoPlayer
    private lateinit var list: LinearLayout
    private lateinit var nowTitle: TextView
    private lateinit var nowArtist: TextView
    private lateinit var playButton: Button
    private val songs = mutableListOf<Song>()
    private var current = 0

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = android.graphics.Color.rgb(16,16,26)
        player = ExoPlayer.Builder(this).build()
        buildUi()
        requestAudioPermission()
    }

    private fun buildUi() {
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(22, 24, 22, 18); setBackgroundColor(0xFF10101A.toInt()) }
        val heading = TextView(this).apply { text = "NAVA PLAYER  ♪"; textSize = 25f; setTextColor(0xFFFFFFFF.toInt()); gravity = Gravity.CENTER; typeface = android.graphics.Typeface.DEFAULT_BOLD }
        root.addView(heading, LinearLayout.LayoutParams(-1, 64))
        val sub = TextView(this).apply { text = "موسیقی‌های گوشی تو، با حال‌وهوای تازه"; textSize = 14f; setTextColor(0xFFB8B4C8.toInt()); gravity = Gravity.CENTER }
        root.addView(sub, LinearLayout.LayoutParams(-1, 40))
        val scroll = ScrollView(this)
        list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        scroll.addView(list)
        root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        val panel = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(16,16,16,10); setBackgroundColor(0xFF211C31.toInt()) }
        nowTitle = TextView(this).apply { text = "هنوز آهنگی انتخاب نشده"; textSize = 17f; setTextColor(-1); gravity = Gravity.CENTER }
        nowArtist = TextView(this).apply { text = "NAVA PLAYER"; textSize = 12f; setTextColor(0xFFB8B4C8.toInt()); gravity = Gravity.CENTER }
        panel.addView(nowTitle); panel.addView(nowArtist)
        val controls = LinearLayout(this).apply { gravity = Gravity.CENTER; orientation = LinearLayout.HORIZONTAL }
        val prev = Button(this).apply { text = "قبلی"; setOnClickListener { if (songs.isNotEmpty()) playAt((current - 1 + songs.size) % songs.size) } }
        playButton = Button(this).apply { text = "پخش"; setOnClickListener { if (player.isPlaying) { player.pause(); text = "پخش" } else { player.play(); text = "مکث" } } }
        val next = Button(this).apply { text = "بعدی"; setOnClickListener { if (songs.isNotEmpty()) playAt((current + 1) % songs.size) } }
        controls.addView(prev); controls.addView(playButton); controls.addView(next)
        panel.addView(controls)
        root.addView(panel, LinearLayout.LayoutParams(-1, -2))
        setContentView(root)
    }

    private fun requestAudioPermission() {
        val permission = if (Build.VERSION.SDK_INT >= 33) Manifest.permission.READ_MEDIA_AUDIO else Manifest.permission.READ_EXTERNAL_STORAGE
        if (ContextCompat.checkSelfPermission(this, permission) == PackageManager.PERMISSION_GRANTED) loadSongs()
        else ActivityCompat.requestPermissions(this, arrayOf(permission), 41)
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == 41 && grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED) loadSongs()
        else Toast.makeText(this, "برای نمایش آهنگ‌ها اجازه دسترسی به فایل‌های صوتی لازم است", Toast.LENGTH_LONG).show()
    }

    private fun loadSongs() {
        songs.clear()
        val collection = if (Build.VERSION.SDK_INT >= 29) MediaStore.Audio.Media.getContentUri(MediaStore.VOLUME_EXTERNAL) else MediaStore.Audio.Media.EXTERNAL_CONTENT_URI
        val projection = arrayOf(MediaStore.Audio.Media._ID, MediaStore.Audio.Media.TITLE, MediaStore.Audio.Media.ARTIST)
        val selection = "${MediaStore.Audio.Media.IS_MUSIC} != 0"
        val sort = "${MediaStore.Audio.Media.TITLE} COLLATE NOCASE ASC"
        contentResolver.query(collection, projection, selection, null, sort)?.use { c: Cursor ->
            val idCol = c.getColumnIndexOrThrow(MediaStore.Audio.Media._ID)
            val titleCol = c.getColumnIndexOrThrow(MediaStore.Audio.Media.TITLE)
            val artistCol = c.getColumnIndexOrThrow(MediaStore.Audio.Media.ARTIST)
            while (c.moveToNext()) {
                val id = c.getLong(idCol)
                songs.add(Song(id, c.getString(titleCol) ?: "بدون عنوان", c.getString(artistCol) ?: "هنرمند ناشناس", ContentUris.withAppendedId(collection, id)))
            }
        }
        list.removeAllViews()
        if (songs.isEmpty()) {
            list.addView(TextView(this).apply { text = "آهنگی در حافظه گوشی پیدا نشد."; setTextColor(-1); textSize = 16f; gravity = Gravity.CENTER; setPadding(8,40,8,40) })
        } else songs.forEachIndexed { index, song ->
            val item = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(12,14,12,14); setBackgroundColor(if (index % 2 == 0) 0xFF181824.toInt() else 0xFF141420.toInt()); isClickable = true; isFocusable = true; setOnClickListener { playAt(index) } }
            item.addView(TextView(this).apply { text = song.title; textSize = 16f; setTextColor(-1) })
            item.addView(TextView(this).apply { text = song.artist; textSize = 12f; setTextColor(0xFFAAA4BC.toInt()) })
            list.addView(item, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = 5 })
        }
    }

    private fun playAt(index: Int) {
        if (songs.isEmpty()) return
        current = index
        val song = songs[current]
        player.setMediaItem(MediaItem.fromUri(song.uri))
        player.prepare(); player.play()
        nowTitle.text = song.title; nowArtist.text = song.artist; playButton.text = "مکث"
    }

    override fun onDestroy() { player.release(); super.onDestroy() }
}
