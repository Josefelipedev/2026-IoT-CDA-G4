from PIL import ImageDraw

if not hasattr(ImageDraw.ImageDraw, 'textsize'):
	def _textsize(self, text, font = None, spacing = 4, *args, **kwargs):
		left, top, right, bottom = self.multiline_textbbox((0, 0), text, font = font, spacing = spacing)
		return (right, bottom)

	ImageDraw.ImageDraw.textsize = _textsize
