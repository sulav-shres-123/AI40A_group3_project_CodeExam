/* Profile photo crop: pick an image, drag/zoom inside the square, save a 512x512 JPEG. */
(function () {
  var photoInput = document.getElementById("photo");
  var cropBox = document.getElementById("cropBox");
  var stage = document.getElementById("cropStage");
  var cropImage = document.getElementById("cropImage");
  var zoomInput = document.getElementById("cropZoom");
  var cropError = document.getElementById("cropError");
  var preview = document.getElementById("cropPreview");
  var form = photoInput && photoInput.form;
  var saveButton = document.getElementById("savePhoto");
  if (!photoInput || !cropBox || !stage || !cropImage || !zoomInput || !form) return;
  // #20: nothing to save until a photo is chosen (Remove photo stays available)
  function syncSave() {
    if (saveButton) saveButton.disabled = !(photoInput.files && photoInput.files.length);
  }
  syncSave();

  var MAX_UPLOAD_BYTES = 32 * 1024 * 1024;
  var OUTPUT_SIZE = 512;
  var SUPPORTED = ["image/png", "image/jpeg", "image/gif", "image/webp", "image/bmp", "image/x-ms-bmp"];
  var objectUrl = null;
  var exporting = false;
  var drag = null;
  var state = { ready: false, zoom: 1, cx: 0.5, cy: 0.5, last: null };

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
  }

  function render() {
    if (!state.ready || !cropImage.naturalWidth) return;
    var box = stage.clientWidth || 280;
    var width = cropImage.naturalWidth;
    var height = cropImage.naturalHeight;
    var cover = Math.max(box / width, box / height);
    var scale = cover * state.zoom;
    var drawW = width * scale;
    var drawH = height * scale;
    var viewW = box / scale;
    var viewH = box / scale;
    var halfX = (box / drawW) / 2;
    var halfY = (box / drawH) / 2;
    state.cx = clamp(state.cx, halfX, 1 - halfX);
    state.cy = clamp(state.cy, halfY, 1 - halfY);
    var sx = clamp(state.cx * width - viewW / 2, 0, width - viewW);
    var sy = clamp(state.cy * height - viewH / 2, 0, height - viewH);

    cropImage.style.width = drawW + "px";
    cropImage.style.height = drawH + "px";
    cropImage.style.left = (-sx * scale) + "px";
    cropImage.style.top = (-sy * scale) + "px";
    state.last = { width: width, height: height, scale: scale, drawW: drawW, drawH: drawH,
                   viewW: viewW, viewH: viewH, sx: sx, sy: sy, box: box };
  }

  function resetCrop() {
    state = { ready: false, zoom: 1, cx: 0.5, cy: 0.5, last: null };
    cropBox.hidden = true;
    if (preview) preview.hidden = false;
    cropError.textContent = "";
    zoomInput.value = "1";
    zoomInput.disabled = true;
    if (objectUrl) {
      URL.revokeObjectURL(objectUrl);
      objectUrl = null;
    }
  }

  photoInput.addEventListener("change", function () {
    resetCrop();
    syncSave();
    var file = photoInput.files && photoInput.files[0];
    if (!file) return;
    if (file.size > MAX_UPLOAD_BYTES) {
      photoInput.value = "";
      syncSave();
      cropError.textContent = "That photo is too large. Choose an image under 32 MB.";
      return;
    }
    if (SUPPORTED.indexOf(file.type) === -1) {
      // Let the server show its normal validation message for unsupported files.
      return;
    }
    objectUrl = URL.createObjectURL(file);
    cropImage.onload = function () {
      state = { ready: true, zoom: 1, cx: 0.5, cy: 0.5, last: null };
      cropBox.hidden = false;
      if (preview) preview.hidden = true;
      zoomInput.disabled = false;
      render();
      stage.focus();
    };
    cropImage.onerror = function () {
      cropBox.hidden = true;
    };
    cropImage.src = objectUrl;
  });

  zoomInput.addEventListener("input", function () {
    state.zoom = parseFloat(zoomInput.value) || 1;
    render();
  });

  stage.addEventListener("pointerdown", function (event) {
    if (!state.ready) return;
    drag = { id: event.pointerId, x: event.clientX, y: event.clientY };
    stage.setPointerCapture(event.pointerId);
    stage.classList.add("is-dragging");
    event.preventDefault();
  });

  stage.addEventListener("pointermove", function (event) {
    if (!drag || drag.id !== event.pointerId || !state.last) return;
    var dx = event.clientX - drag.x;
    var dy = event.clientY - drag.y;
    drag.x = event.clientX;
    drag.y = event.clientY;
    state.cx -= dx / state.last.drawW;
    state.cy -= dy / state.last.drawH;
    render();
  });

  function endDrag(event) {
    if (!drag || drag.id !== event.pointerId) return;
    drag = null;
    stage.classList.remove("is-dragging");
    try { stage.releasePointerCapture(event.pointerId); } catch (error) { /* already released */ }
  }
  stage.addEventListener("pointerup", endDrag);
  stage.addEventListener("pointercancel", endDrag);

  stage.addEventListener("keydown", function (event) {
    if (!state.ready || !state.last) return;
    var step = 16;
    if (event.key === "ArrowLeft") state.cx -= step / state.last.drawW;
    else if (event.key === "ArrowRight") state.cx += step / state.last.drawW;
    else if (event.key === "ArrowUp") state.cy -= step / state.last.drawH;
    else if (event.key === "ArrowDown") state.cy += step / state.last.drawH;
    else if (event.key === "+" || event.key === "=") {
      state.zoom = clamp(state.zoom + 0.1, 1, 3);
      zoomInput.value = String(state.zoom);
    } else if (event.key === "-") {
      state.zoom = clamp(state.zoom - 0.1, 1, 3);
      zoomInput.value = String(state.zoom);
    } else {
      return;
    }
    event.preventDefault();
    render();
  });

  window.addEventListener("resize", render);

  function attachCroppedFile(canvas, callback) {
    canvas.toBlob(function (blob) {
      if (!blob) {
        callback(false);
        return;
      }
      try {
        var transfer = new DataTransfer();
        transfer.items.add(new File([blob], "profile-crop.jpg", { type: "image/jpeg" }));
        photoInput.files = transfer.files;
        callback(true);
      } catch (error) {
        callback(false);
      }
    }, "image/jpeg", 0.92);
  }

  form.addEventListener("submit", function (event) {
    if (event.submitter && event.submitter.value === "remove") return;
    if (!state.ready || !state.last) return;   // no crop preview: normal upload / server errors
    event.preventDefault();
    if (exporting) return;
    exporting = true;

    var info = state.last;
    var canvas = document.createElement("canvas");
    canvas.width = OUTPUT_SIZE;
    canvas.height = OUTPUT_SIZE;
    var ctx = canvas.getContext("2d");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, OUTPUT_SIZE, OUTPUT_SIZE);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(cropImage, info.sx, info.sy, info.viewW, info.viewH,
                  0, 0, OUTPUT_SIZE, OUTPUT_SIZE);

    attachCroppedFile(canvas, function (attached) {
      // If the browser refuses DataTransfer, fall back to uploading the original file;
      // the server still resizes it (just without the chosen crop).
      if (!attached) state.ready = false;
      form.submit();
    });
  });
})();
