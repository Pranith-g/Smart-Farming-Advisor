import os
import sys

# Training helper script for PlantVillage Transfer Learning using MobileNetV2.
# Farmers or developers can run this script on a machine equipped with a GPU (e.g., Google Colab).
# It will download, preprocess, train, and output the model.keras file.

print("""
================================================================================
CROP DISEASE TRAINING PIPELINE (TRANSFER LEARNING VIA MOBILENETV2)
================================================================================
This script prepares and trains a MobileNetV2 model on the PlantVillage dataset
to classify crop leaves into healthy or diseased categories.

To run this script locally or in a cloud notebook (Colab/Kaggle):
1. Install requirements:
   pip install tensorflow numpy pillow urllib3

2. Run the script:
   python train_model.py
================================================================================
""")

def setup_and_train():
    try:
        import tensorflow as tf
        from tensorflow.keras import layers, models
        from tensorflow.keras.applications import MobileNetV2
    except ImportError:
        print("[ERROR] TensorFlow/Keras is not installed. Please run: pip install tensorflow")
        return

    # 1. Define Paths
    DATA_DIR = "/content/dataset/CropDoctor_V1"
    MODEL_DIR = "./models"
    os.makedirs(MODEL_DIR, exist_ok=True)
    os.makedirs(DATA_DIR, exist_ok=True)

    # 2. Download PlantVillage Dataset
    # Since downloading 800MB from python can be slow, we recommend using tensorflow_datasets
    # or downloading the zip archive manually. Here we set up the Dataset pipeline.
    print("[INFO] Setting up dataset directory. Please ensure leaf images are present in:", DATA_DIR)
    
    # 3. Data Augmentation and Preprocessing
    print("[INFO] Preparing data generators...")
    IMAGE_SIZE = (224, 224)
    BATCH_SIZE = 32

    # In Colab/Kaggle, you can download the PlantVillage dataset zip and extract it:
    # !wget https://github.com/spMohanty/PlantVillage-Dataset/archive/refs/heads/master.zip
    # !unzip -q master.zip

    try:
        # Load train and validation sets from directory
        train_ds = tf.keras.utils.image_dataset_from_directory(
            DATA_DIR,
            validation_split=0.2,
            subset="training",
            seed=123,
            image_size=IMAGE_SIZE,
            batch_size=BATCH_SIZE,
            label_mode="categorical"
        )

        val_ds = tf.keras.utils.image_dataset_from_directory(
            DATA_DIR,
            validation_split=0.2,
            subset="validation",
            seed=123,
            image_size=IMAGE_SIZE,
            batch_size=BATCH_SIZE,
            label_mode="categorical"
        )
    except Exception as e:
        print(f"[WARNING] Could not load dataset from {DATA_DIR}. Error: {e}")
        print("[INFO] You can mock download/generate dummy data for structure check.")
        return

    class_names = train_ds.class_names
    num_classes = len(class_names)
    print(f"[INFO] Found {num_classes} classes: {class_names}")

    # Prefetch datasets for performance
    AUTOTUNE = tf.data.AUTOTUNE
    train_ds = train_ds.cache().prefetch(buffer_size=AUTOTUNE)
    val_ds = val_ds.cache().prefetch(buffer_size=AUTOTUNE)

    # 4. Transfer Learning Model Setup
    print("[INFO] Loading MobileNetV2 base model pre-trained on ImageNet...")
    base_model = MobileNetV2(input_shape=(224, 224, 3), include_top=False, weights="imagenet")
    base_model.trainable = False  # Freeze the base model weights

    # Build model classification heads
    model = models.Sequential([
        layers.Rescaling(1./255, input_shape=(224, 224, 3)), # Rescale input pixels
        base_model,
        layers.GlobalAveragePooling2D(),
        layers.Dropout(0.2),
        layers.Dense(num_classes, activation="softmax")
    ])

    model.compile(
        optimizer="adam",
        loss="categorical_crossentropy",
        metrics=["accuracy"]
    )

    model.summary()

    # 5. Training
    EPOCHS = 10
    print(f"[INFO] Starting model training for {EPOCHS} epochs...")
    history = model.fit(
        train_ds,
        validation_data=val_ds,
        epochs=EPOCHS
    )

    # 6. Save Model
    save_path = os.path.join(MODEL_DIR, "disease_model.keras")
    model.save(save_path)
    print(f"[SUCCESS] Model successfully trained and saved to: {save_path}")

if __name__ == "__main__":
    setup_and_train()
